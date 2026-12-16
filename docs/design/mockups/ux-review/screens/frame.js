const step=location.pathname.split('/').pop().split('.')[0];
const proposed=new URLSearchParams(location.search).get('view')==='proposed';
const go=step=>parent.postMessage({step},location.origin);
const byText=(selector,txt)=>[...document.querySelectorAll(selector)].find(e=>e.textContent.trim()===txt);
function action(label,fn){
 const b=document.createElement('button');b.type='button';b.textContent=label;b.className='review-action';wire(b,fn);return b
}
function wire(el,fn){if(!el||el.disabled)return;el.tabIndex=0;el.dataset.reviewAction='true';el.addEventListener('click',fn)}
function card(title,copy){
 const el=document.createElement('section');el.className='review-card';
 const h=document.createElement('h2');h.textContent=title;el.append(h);
 const p=document.createElement('p');p.textContent=copy;el.append(p);return el
}
function mobileTab(chat){
 const row=document.querySelector('[data-workspace-row]');row.dataset.mobile=chat?'chat':'work';
 document.querySelectorAll('[role=tab]').forEach((el,i)=>{const selected=chat===(i===0);el.setAttribute('aria-selected',String(selected));el.style.borderBottom=selected?'2px solid currentColor':''});
}
if(step==='student'){
 document.querySelectorAll('[role=tab]').forEach((el,i)=>wire(el,()=>mobileTab(i===0)));
}
if(proposed){
 if(step==='teacher'){
  const c=card('Next activity','Build the tutor conversation and workbench your students will open.');
  c.append(action('Set up an activity',()=>go('canvas')));
  document.querySelector('[role=tablist]').after(c);
 }else if(step==='research'){
  const brand=byText('span','AIPLA Teacher');if(brand)brand.textContent='AIPLA Researcher';
  const title=document.querySelector('main h1');title.textContent='Lesson evidence';
  const subtitle=title.parentElement.querySelector('p');if(subtitle)subtitle.textContent='Compare observations across lessons for the selected class.';
  const list=document.querySelector('[data-testid=lessons-list]');
  const c=card('Pendulum investigation','Two lessons in Physics lab used the same activity. Compare the group observations behind each lesson.');
  const compare=action('Compare lessons',()=>{
    compare.remove();const h=document.createElement('h3');h.textContent='Explaining a repeated measurement';c.append(h);
    for(const [date,n,group,quote] of [['10 December',2,'Group 2','We timed ten swings twice so one early click would matter less.'],['3 December',1,'Group 1','We started the timer again because our first result looked different.']]){
      const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('p');
      s.textContent=date+' · '+n+' of 2 groups · View source';
      p.textContent='Example transcript · '+group+' · “'+quote+'”';d.append(s,p);c.append(d)
    }});
  c.append(compare);list.before(c);
 }else if(step==='student'){
  const box=document.querySelector('section[aria-label=Measurements]')||document.querySelector('[aria-label="Measurements Time for ten swings row 1"]').closest('section');
  const cells=[...box.querySelectorAll('input')];cells.forEach(el=>el.tabIndex=0);
  const old=byText('p','Send a message to start the conversation.');const greeting=card('Physics tutor','I can help you calculate the period from your measurements or compare two trials.');old.replaceWith(greeting);
  const reply=document.createElement('p');reply.setAttribute('role','status');greeting.append(reply);
  const instruction=box.querySelector('p:last-child');
  instruction.after(action('Ask about my measurement',()=>{
    const secs=Number(cells[0].value.trim().replace(',','.'));
    if(!Number.isFinite(secs)||secs<=0){cells[0].setCustomValidity('Enter a positive time in seconds.');cells[0].reportValidity();cells[0].focus();return}
    reply.textContent='Your first trial took '+secs+' seconds for ten swings. That gives '+Number((secs/10).toFixed(3))+' seconds per swing. How close is your next trial?';
    mobileTab(true);greeting.scrollIntoView({block:'nearest'});
  }));cells[0].oninput=()=>cells[0].setCustomValidity('');
 }else{
  const next=target=>()=>go(target);
  wire(document.querySelector('[aria-label="Edit Concept map"]'),next('workspace-add-conceptMap'));
  wire(byText('button','Configure workbench'),next('workbench'));
  wire(byText('button','Tutor and opening'),next('tutor'));
  document.querySelectorAll('button').forEach(b=>{
   if(/^Add to the work/.test(b.textContent.trim()))wire(b,next('tools'));
   if(b.dataset.testid?.startsWith('workspace-add-'))wire(b,next(b.dataset.testid));
  });
  const back=step==='tools'||step.startsWith('workspace-add-')?'workbench':'canvas';
  document.querySelectorAll('[aria-label=Close]').forEach(b=>wire(b,next(back)));
  if(step==='canvas')wire(byText('button','Cancel'),next('teacher'));
  else document.addEventListener('keydown',e=>{if(e.key==='Escape')go(back)});
 }
}
