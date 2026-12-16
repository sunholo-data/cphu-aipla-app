const $ = id => document.getElementById(id);
const names = {teacher:'Teacher', student:'Student', research:'Researcher'};
const tasks = {
 teacher:'Open “Set up an activity”, then explore the tutor and workbench from the student preview.',
 student:'Enter a time for ten swings and ask the tutor about your measurement.',
 research:'Choose “Compare lessons”, then open the source for a group observation.'
};
let role, view='proposed', step;
function show(next=role) {
 step=next;
 $('screen').src='/screens/'+step+'.html?view='+view;
 for(const v of ['current','proposed']) $(v).setAttribute('aria-pressed',String(v===view));
 $('hint').textContent=view==='current'?'Current dev/test layout · English example data · Read-only capture':tasks[role];
 $('restart').hidden=view==='current';
}
function selectRole(){
 role=Object.hasOwn(names,location.hash.slice(1))?location.hash.slice(1):'teacher';
 document.querySelectorAll('nav a').forEach(a=>a.toggleAttribute('aria-current',a.hash==='#'+role));
 show();
}
for(const v of ['current','proposed']) $(v).onclick=()=>{view=v;show(step)};
$('restart').onclick=()=>show();
window.addEventListener('hashchange',selectRole);
window.addEventListener('message',e=>{
 if(e.origin!==location.origin||e.source!==$('screen').contentWindow||view!=='proposed')return;
 if(role==='teacher'&&/^(teacher|canvas|tutor|workbench|tools|workspace-add-(sim|checklist|table|chart|calculator|note|writing|solution|document|conceptMap))$/.test(e.data?.step))show(e.data.step);
});
const form=document.querySelector('form');
$('review').onclick=()=>{form.reset();form.elements.note.setCustomValidity('');$('context').textContent=names[role]+' · '+view+' · '+step;$('status').textContent='';$('feedback').showModal()};
$('close').onclick=()=>$('feedback').close();
form.onsubmit=async e=>{
 e.preventDefault();const {decision,note}=form.elements;
 if(decision.value!=='Approve design'&&!note.value.trim()){note.setCustomValidity('Add your feedback before saving.');note.reportValidity();return}
 const submit=form.querySelector('button:not([type])');submit.disabled=true;
 try{const r=await fetch('/reviews',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({screen:role,decision:decision.value,note:'['+view+' / '+step+'] '+note.value.trim()})});if(!r.ok)throw Error();$('status').textContent='Review saved.'}catch{$('status').textContent='Could not save your review. Please try again.'}finally{submit.disabled=false}
};
form.elements.note.oninput=()=>form.elements.note.setCustomValidity('');
selectRole();
