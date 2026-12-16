# Collecting feedback on the AIPLA test site

Use [teacher sign-in on test](https://aipla-test.ku.dk/teacher/sign-in) for a review with teachers. The test environment has its own accounts, classes, reports and group codes. Check the TEST banner first. Use a practice class and fictional material. A visitor can explore the recorded demo. Live tutor use and creation of join codes require pilot access.

## A short task for teachers

1. Open [Classes](https://aipla-test.ku.dk/teacher/classes) and find [Activities](https://aipla-test.ku.dk/teacher/activities).
2. Start a [new activity](https://aipla-test.ku.dk/teacher/activities/new). Try adding a table, switching to the full editor and returning to the canvas. Check that the columns are still there. Stop at review.
3. On the page you want to discuss, choose **Feedback** in the header. On the smallest screens look for the speech bubble with a plus.
4. Choose **Worked well** or **Needs work**. Pick a topic if useful. A short note about what you tried, expected and saw helps the team reproduce the issue. Leave out names, student work, links and codes.
5. Choose **Send feedback** and wait for confirmation. Use a separate report for another observation. Closing the form before sending discards the draft.

For a student walkthrough, give the group a fresh test code and the [group join link](https://aipla-test.ku.dk/group). Once joined, the lesson picker and student workspace offer ratings and topics only.

## Reviewing responses

Sign in with an account that has the researcher role in **test** and open [Insights → Feedback](https://aipla-test.ku.dk/teacher/insights/feedback). In Danish the route is **Indsigt → Feedback**. Choose a page or topic to see its counts, then select a rating to read individual responses. **Refresh** loads the newest 200 responses. Counts describe responses in the loaded set. People can submit more than once.

Dev has a separate inbox at the same path. The app enables this tool only on dev, test and local deployments. The server independently checks the environment and identity. Changing a user's role is unnecessary for submitting reports.

## Data handling

The API saves a fixed page category, rating, optional topic, interface language, broad screen size, time rounded to a minute and any teacher note. A random request ID makes retries safe. The report contains no automatic capture of the URL, page content, account, class, group, session, screenshot or chat. Users still authenticate to the app. A teacher can type identifying information, so treat notes as private and avoid copying them into public issues. The API rejects common links, email addresses, credentials and code formats.

The backend writes to the environment's `ui_feedback` collection. Client database access is denied. The 200-response display limit does not delete older reports. Use the project's data handling process to remove test data at the end of a review.
