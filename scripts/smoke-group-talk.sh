#!/usr/bin/env bash
# smoke-group-talk.sh [dev|test|prod] — a group-talk tutor hears what the group
# SAID, on a deployed env, through the routes a classroom uses
# (group-talk-to-tutor M0–M2, 2026-11-30):
#
#   1. sign in as the test teacher (exists on all three envs; password in this
#      repo by decision, 2026-09-28)
#   2. find (or create once) the teacher's "Smoke: group talk" class, switch
#      lesson recording on, and give it a tutor whose approach is group_talk
#      (Accountable Talk) — the class picker's own PUT, so the 409 gate runs
#   3. join as a group, create a throwaway activity
#   4. RECORD: a sentence spoken by macOS `say` is uploaded through the real
#      segment upload, transcribed by the env's real STT
#   5. wait until the group's transcript has the text AND says tutorHears
#   6. ask the tutor what the group just said (one real model turn) and check
#      the reply names the thing only the recording contained
#   7. always: erase the group's recordings and delete the activity
#
# Costs one STT call on a few seconds of audio and one tutor turn. macOS only
# (`say`). The chat-log column is checked separately: the sink lands rows a
# minute or two later (see the hint printed at the end).
set -euo pipefail

ENV="${1:-dev}"
case "$ENV" in
  dev)  URL="https://aipla-v01-frontend-wgwhd7mspa-lz.a.run.app" ;;
  test) URL="https://aipla-test.ku.dk" ;;
  prod) URL="https://aipla.ku.dk" ;;
  *) echo "usage: $0 [dev|test|prod]" >&2; exit 2 ;;
esac
URL="${SMOKE_URL:-$URL}"
PROXY="$URL/api/proxy"
TEACHER_EMAIL="${TEST_TEACHER_EMAIL:-test-teacher@example.dk}"
TEACHER_PASSWORD="${TEST_TEACHER_PASSWORD:-aipla-demo-1}"
CLASS_NAME="Smoke: group talk"
# Something the tutor can only know from the recording.
MARKER="copper"
SPOKEN="We think the copper ball lands first, because it is heavier than the wooden one."

fail() { echo "FAIL  $*" >&2; exit 1; }
ok() { echo "OK    $*"; }
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
command -v say >/dev/null || fail "needs macOS 'say' to make the spoken segment"

WORK="$(mktemp -d -t smoke_group_talk.XXXX)"
echo "== smoke-group-talk: $ENV ($URL) =="

# The env's OWN Firebase key (a dev-project token is refused on test/prod with
# 401, which the other smoke scripts' hardcoded dev key does not show).
TOKEN="$(TEACHER_EMAIL="$TEACHER_EMAIL" TEACHER_PASSWORD="$TEACHER_PASSWORD" \
  "$(dirname "$0")/mint-test-teacher-token.sh" "$ENV" 2>/dev/null | tail -1)"
[ -n "$TOKEN" ] || fail "could not sign in as $TEACHER_EMAIL"
ok "signed in as $TEACHER_EMAIL"
T=(-H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")

SKILL_ID="$(curl -fsS "${T[@]}" "$PROXY/api/skills" \
  | json "next((s.get('skillId') or s.get('skill_id') for s in (d if isinstance(d, list) else d.get('skills', [])) if s.get('name') == 'concept-dialogue'), '')")"
[ -n "$SKILL_ID" ] || fail "concept-dialogue is not seeded on $ENV"

CLASS_ROW="$(curl -fsS "${T[@]}" "$PROXY/api/classes" | CLASS_NAME="$CLASS_NAME" python3 -c "
import json, os, sys
d = json.load(sys.stdin)
rows = d if isinstance(d, list) else d.get('classes', [])
for c in rows:
    if c.get('name') == os.environ['CLASS_NAME'] and not c.get('revoked'):
        revoked = set(c.get('revokedGroupCodes') or [])
        live = [g for g in (c.get('groupCodes') or []) if g not in revoked]
        print(c['classId'], live[0] if live else '')
        break
")"
CLASS_ID="${CLASS_ROW%% *}"
CODE="${CLASS_ROW#* }"
if [ -z "$CLASS_ID" ]; then
  CLASS_ID="$(curl -fsS -X POST "${T[@]}" "$PROXY/api/classes" -d "{\"name\":\"$CLASS_NAME\"}" | json "d['classId']")"
  CODE=""
  ok "created class $CLASS_ID (first run on $ENV)"
else
  ok "reusing class $CLASS_ID"
fi
if [ -z "$CODE" ] || [ "$CODE" = "$CLASS_ID" ]; then
  CODE="$(curl -fsS -X POST "${T[@]}" "$PROXY/api/classes/$CLASS_ID/groups" -d '{"count":1}' | json "d['codes'][0]")"
  ok "minted join code $CODE"
fi

curl -fsS -o /dev/null -X PUT "${T[@]}" "$PROXY/api/voice/class/$CLASS_ID/capabilities" -d '{"recordingEnabled":true}' \
  || fail "could not switch lesson recording on"
TUTOR="$(curl -fsS "${T[@]}" "$PROXY/api/tutors" \
  | json "next((t['id'] for t in (d if isinstance(d, list) else d.get('tutors', [])) if t.get('requiresGroupTalk')), '')")"
[ -n "$TUTOR" ] || fail "no tutor on $ENV teaches a group_talk approach (assign Accountable Talk to one)"
curl -fsS -o /dev/null -X PUT "${T[@]}" "$PROXY/api/tutors/class/$CLASS_ID" -d "{\"tutorId\":\"$TUTOR\"}" \
  || fail "the class refused tutor $TUTOR"
ok "class records, tutor $TUTOR (group_talk)"

STUDENT="$(curl -fsS -X POST -H "Content-Type: application/json" "$PROXY/api/auth/group/join" \
  -d "{\"group_id\":\"$CODE\"}" | json "d['token']")"
[ -n "$STUDENT" ] || fail "student join with $CODE returned no token"
S=(-H "Authorization: Bearer $STUDENT")
ok "joined as group $CODE"

AID=""
cleanup() {
  curl -sS -o /dev/null -X DELETE "${T[@]}" "$PROXY/api/voice/recording/group/$CODE" || true
  [ -n "$AID" ] && curl -sS -o /dev/null -X DELETE "${T[@]}" "$PROXY/api/activities/$AID" || true
  rm -rf "$WORK"
}
trap cleanup EXIT

AID="$(curl -fsS -X POST "${T[@]}" "$PROXY/api/activities" \
  -d "{\"skillId\":\"$SKILL_ID\",\"classId\":\"$CLASS_ID\",\"title\":\"Smoke: group talk\",\"teachingGoal\":\"Smoke test - safe to delete. Falling objects.\",\"language\":\"en\"}" \
  | json "d['activityId']")"
ok "activity $AID"

# A clean slate: last run's segments would otherwise satisfy the wait below.
curl -sS -o /dev/null -X DELETE "${T[@]}" "$PROXY/api/voice/recording/group/$CODE" || true

say -v Daniel -o "$WORK/seg.wav" --data-format=LEI16@16000 "$SPOKEN"
curl -fsS -o /dev/null "${S[@]}" -X POST "$PROXY/api/voice/recording" \
  -F "audio=@$WORK/seg.wav;type=audio/wav" -F "durationMs=5000" -F "seq=0" -F "lang=en" \
  || fail "the recording upload was refused"
ok "uploaded a spoken segment"

HEARS=""
for _ in $(seq 1 30); do
  STATE="$(curl -fsS "${S[@]}" "$PROXY/api/voice/recording/me/transcript?activityId=$AID" \
    | json "('yes' if '$MARKER' in d.get('text','').lower() else 'no') + ' ' + str(d.get('tutorHears'))")"
  [ "${STATE%% *}" = "yes" ] && { HEARS="${STATE#* }"; break; }
  sleep 4
done
[ -n "$HEARS" ] || fail "the segment was never transcribed with '$MARKER' in it"
[ "$HEARS" = "True" ] || fail "transcript is there but tutorHears=$HEARS"
ok "transcribed, and the panel says the tutor hears it"

SESSION="$(curl -fsS "${S[@]}" -H "Content-Type: application/json" -X POST "$PROXY/api/auth/group/session" \
  -d "{\"skillId\":\"$SKILL_ID\",\"activityId\":\"$AID\"}" | json "d.get('sessionId') or d.get('session_id')")"
BODY="$(SESSION="$SESSION" AID="$AID" python3 -c "
import json, os
print(json.dumps({
  'threadId': os.environ['SESSION'], 'runId': 'smoke-group-talk',
  'messages': [{'id': 'm1', 'role': 'user',
                'content': 'We just discussed this out loud in our group. What did we say about which ball lands first?'}],
  'state': {}, 'tools': [], 'context': [],
  'forwardedProps': {'activity_id': os.environ['AID']},
}))")"
curl -sS -N --max-time 120 -X POST "${S[@]}" -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d "$BODY" "$PROXY/api/skill/$SKILL_ID/stream" > "$WORK/stream.txt"
REPLY="$(python3 - "$WORK/stream.txt" <<'PY'
import json, sys
out = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    if line.startswith("data:"):
        try:
            e = json.loads(line[5:])
        except ValueError:
            continue
        if e.get("type") == "TEXT_MESSAGE_CONTENT":
            out.append(e.get("delta", ""))
print("".join(out))
PY
)"
[ -n "$REPLY" ] || fail "the tutor sent no text (stream in $WORK/stream.txt)"
echo "      tutor: ${REPLY:0:300}"
# The test teacher is a VISITOR on prod (not on the access register), and a
# visitor's lesson replays a recorded session instead of spending on a model
# (backend/skills/replay_source.py). Steps 4-5 still ran for real; the tutor
# turn cannot be checked with this account there.
case "$REPLY" in
  *"Recorded demonstration"*|*"Optaget demonstration"*)
    echo "SKIP  the tutor turn: $TEACHER_EMAIL is a visitor on $ENV, so the tutor replays a demo"
    echo "== PARTIAL: recording, transcript and the tutor-hears gate checked on $ENV; the reply needs a registered teacher =="
    exit 0 ;;
esac
case "$(printf '%s' "$REPLY" | tr '[:upper:]' '[:lower:]')" in
  *"$MARKER"*) ok "the tutor built on what the group said ('$MARKER' came only from the recording)" ;;
  *) fail "the reply does not mention '$MARKER' — the tutor did not hear the group" ;;
esac

echo "== PASS: a group-talk tutor hears the group on $ENV =="
echo "   chat-log flag, in a minute or two:"
echo "   bq query --use_legacy_sql=false 'SELECT ts, role, group_talk_injected FROM chat_logs.chat_turns WHERE session_id=\"$SESSION\" ORDER BY ts'"
