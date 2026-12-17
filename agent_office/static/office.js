'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value).replace(/[&<>"']/g,
  c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={
  folder:'M3 5h7l2 3h9v12H3z M3 10h18',
  settings:'M9 3h6l.6 2.5 1.6.9 2.5-.7 2.4 4-1.9 2v1.6l1.9 2-2.4 4-2.5-.7-1.6.9L15 22H9l-.6-2.5-1.6-.9-2.5.7-2.4-4 1.9-2v-1.6l-1.9-2 2.4-4 2.5.7 1.6-.9z M15.5 12.5a3.5 3.5 0 1 0-7 0 3.5 3.5 0 1 0 7 0',
  flask:'M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
  refresh:'M20 5v6h-6 M20 11a8 8 0 1 0-1 5',
  grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  list:'M8 5h13 M8 12h13 M8 19h13 M3 5h.5 M3 12h.5 M3 19h.5',
  filter:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M18 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  down:'M6 9l6 6 6-6', next:'M9 6l6 6-6 6',close:'M5 5l14 14M5 19 19 5',
  pulse:'M2 12h5l3-9 4 18 3-9h5',expand:'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
  users:'M14 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M3 20v-1q0-5 7-5t7 5v1M17 4q6 4 0 8m2 3q3 1 3 5',
  terminal:'M4 6l6 6-6 6m8 0h8',copy:'M8 8h12v13H8zM4 16V4h12',
  edit:'M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4'
};
function icon(key) {
  return `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[key]}"/></svg>`;
}
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));

const labels={working:'작업 중',waiting:'응답 필요',idle:'휴식 중',done:'완료',error:'오류',unknown:'확인 불가'};
const order=['waiting','error','working','idle','unknown','done'];
const rank=a=>order.indexOf(a.status);
const offline=location.protocol==='file:';
const memory=new Map();
function saved(key, fallback=''){
  try {return memory.get(key)??localStorage.getItem('office:'+key)??fallback}
  catch{return memory.get(key)??fallback}
}
function save(key,value){
  memory.set(key,value);
  try {localStorage.setItem('office:'+key,value)}catch{}
}
let demo=offline||location.hash==='#demo', folder='.', filter='', mode=saved('view','grid');
let motion=saved('motion',matchMedia('(prefers-reduced-motion: reduce)').matches?'off':'on')==='on';
let live, disconnected=false, frame=0, selected, scenes=[], members=[], groups=[];
const positions=new Map();
function example(){
  const now=Date.now()/1000;
  const teams=[
    ['프론트엔드팀','Codex','web',[
      ['지우','working','화면 컴포넌트 구현 중',4],
      ['하루','working','스타일시트 수정 중',38],
      ['민준','working','반응형 레이아웃 테스트 중',120]]],
    ['백엔드팀','Claude Code','api',[
      ['서준','waiting','데이터베이스 변경 승인 요청',13],
      ['다은','working','API 테스트 실행 중',60]]],
    ['리서치팀','Antigravity','research',[
      ['유나','working','논문 데이터 분석 중',26],
      ['도윤','working','참고 자료 검색 중',86],
      ['소율','done','자료 정리 완료',260]]],
    ['품질관리팀','Codex','tests',[
      ['현우','idle','다음 작업 대기 중',170],
      ['수아','done','통합 테스트 완료',49]]]
  ];
  const tasks=[
    ['로그인 화면 구현','Login.tsx 편집'],['다크 모드 색상 정리','theme.css 편집'],
    ['모바일 레이아웃 검증','npm test 실행'],['회원 테이블 변경','migration.sql 검토'],
    ['인증 API 테스트','pytest 테스트 실행'],['실험군별 차이 분석','compare.py 실행'],
    ['참고 문헌 검토','논문 검색'],['실험 자료 분류','samples.csv 정리'],
    ['배포 전 동작 확인','Git 변경점 검토'],['결제 흐름 검증','통합 테스트 실행']
  ];
  let index=0;
  return {tasks:true,root:'my-workspace',now,hours:24,failures:[],sessions:teams.map(([title,provider,path,staff],i)=>({
    title,provider,path,id:`demo-${path}-0${i+1}`,updated:now-staff[0][3],
    agents:staff.map(([name,status,activity,age])=>{
      const [task,focus]=tasks[index++];
      return {name,status,activity,task,focus,updated:now-age};
    })
  }))};
}
const sample=example();
const data=()=>demo?sample:live;
const age=updated=>{
  const seconds=Math.max(0,Math.floor(data().now-updated));
  if(seconds<10)return '방금 전';
  if(seconds<60)return seconds+'초 전';
  if(seconds<3600)return Math.floor(seconds/60)+'분 전';
  if(seconds<86400)return Math.floor(seconds/3600)+'시간 전';
  return Math.floor(seconds/86400)+'일 전';
};
function providerMark(provider){
  if(provider==='Claude Code')return `<svg viewBox="0 0 32 32" class="mark" aria-hidden="true">${Array.from({length:12},(_,i)=>`<path transform="rotate(${i*30} 16 16)" d="M14.7 16 14 2h3l.6 14" fill="#df7147"/>`).join('')}</svg>`;
  if(provider==='Antigravity')return `<svg viewBox="0 0 32 32" class="mark" fill="none" stroke-linecap="round" stroke-width="5" aria-hidden="true"><path d="M4 24Q8 23 13 9" stroke="#4889f5"/><path d="M13 9Q16 3 19 9" stroke="#ac63e1"/><path d="M19 9Q24 23 28 24" stroke="#ff7564"/></svg>`;
  return `<svg viewBox="0 0 32 32" class="mark" aria-hidden="true"><rect x="2" y="2" width="28" height="28" rx="9" fill="#2866ee"/><path d="M9 11l5 5-5 5m7 0h7" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}
function tag(status) {
  return `<span class="tag ${status}"><i></i>${labels[status]}</span>`;
}
function avatar(a){
  return `<canvas class="avatar v${a.look%4}" width="32" height="32" data-look="${a.look}" aria-hidden="true"></canvas>`;
}
function collect(){
  const d=data(), folders=new Set(['.']);
  for(const row of d.sessions){
    let path=row.path;
    while(path!=='.'){
      folders.add(path);
      path=path.includes('/')?path.slice(0,path.lastIndexOf('/')):'.';
    }
  }
  folders.add(folder);
  const options=[...folders].sort().map(p=>`<option value="${escapeHTML(p)}">${escapeHTML(p==='.'?d.root+' 전체':p)}</option>`).join('');
  if($('folders').innerHTML!==options)$('folders').innerHTML=options;
  $('folders').value=folder;
  $('path').textContent=folder==='.'?d.root:folder;
  $('source').textContent=$('providers').selectedOptions[0].text;
  const rows=d.sessions.map(row=>{
    const key=(demo?'demo':'live')+row.provider+row.id;
    if(!positions.has(key))positions.set(key,[...positions.keys()].filter(k=>k.startsWith(demo?'demo':'live')).length);
    const idx=positions.get(key);
    const title=saved(key)||row.title||`${row.provider} · ${row.id.slice(-6)}`;
    const group={...row,key,title,idx};
    group.staff=row.agents.map((a,i)=>({...a,i,group,look:(idx*3+i)%8}));
    group.ranked=group.staff.slice().sort((a,b)=>rank(a)-rank(b)||a.i-b.i);
    group.lead=group.ranked[0];
    return group;
  });
  groups=rows.filter(g=>(!$('providers').value||g.provider===$('providers').value)
    &&(folder==='.'||g.path===folder||g.path.startsWith(folder+'/')));
  if(!demo)groups.sort((a,b)=>rank(a.lead)-rank(b.lead)||a.idx-b.idx);
  members=groups.flatMap(g=>g.staff).sort((a,b)=>b.updated-a.updated);
}
function overview(){
  $('total').textContent=`${groups.length}개 부서 · ${members.length}명`;
  const entries=Object.keys(labels).map(s=>[s,members.filter(a=>a.status===s).length])
    .filter(([s,n])=>n||!['error','unknown'].includes(s));
  $('stats').innerHTML=`<div class="bar">${entries.map(([s,n])=>n?`<i class="${s}" style="flex:${n}"></i>`:'').join('')}</div>
    <div class="numbers">${entries.map(([s,n])=>`<button class="${s}" data-filter="${s}" aria-pressed="${filter===s}" ${n||s===filter?'':'disabled'}>
    <span><i></i>${labels[s]}</span><strong>${n}</strong></button>`).join('')}</div>`;
  $('all').style.visibility=filter?'visible':'hidden';
}
function headline(a) {
  return a.task || a.focus || a.activity;
}
function latest(a) {
  return [a.focus && a.focus!==a.task ? a.focus : '',a.activity]
    .filter((part,i,all)=>part&&all.indexOf(part)===i).join(' · ');
}
function activity(people) {
  return people.map(a=>`<button class="event" data-id="${a.group.idx}">
    ${avatar(a)}<span class="eventtext"><b>${escapeHTML(a.name)} · ${escapeHTML(a.group.title)}</b>
    <small>${escapeHTML(a.focus||a.activity)}</small></span><time>${age(a.updated)}</time></button>`).join('')||'<p class="muted">활동 기록이 없습니다.</p>';
}
function roster(g){
  return filter ? g.ranked.filter(a=>a.status===filter) : g.ranked;
}
function lineItem(a){
  const title=escapeHTML(`${a.name} · ${headline(a)} · ${latest(a)} · ${age(a.updated)}`);
  return `<span class="assignment ${a.status}" title="${title}">
    ${avatar(a)}<b>${escapeHTML(a.name)}</b><span>${escapeHTML(headline(a))}</span>
    <i aria-label="${labels[a.status]}"></i></span>`;
}
function employee(a){
  return `<span class="person">
    ${avatar(a)}
    <span class="employee">
      <span class="identity"><b>${escapeHTML(a.name)}</b>${!a.i?'<em>팀장</em>':''}</span>
      ${a.task?`<strong>${escapeHTML(a.task)}</strong>`:''}
      <small>${escapeHTML(latest(a))}</small>
    </span>
    <span class="when">${tag(a.status)}<time>${age(a.updated)}</time></span>
  </span>`;
}
function drawAvatars(parent){
  parent.querySelectorAll('[data-look]').forEach(el=>Pixels.avatar(el,Number(el.dataset.look)));
}
function card(g){
  const people=roster(g);
  const path=g.path==='.'?data().root:g.path;
  const isDefault=g.title===g.provider+' · '+g.id.slice(-6);
  const name=isDefault?g.provider.split(' ')[0]+' · '+g.id.slice(-6):g.title;
  const count=filter?`${people.length}/${g.staff.length}명`:`${g.staff.length}명`;
  const extra=people.length>3?`<span class="extra">+${people.length-3}명</span>`:'';
  return `<button class="room" data-id="${g.idx}">
    <span class="roomtop">${providerMark(g.provider)}
      <span class="name" title="${escapeHTML(g.title)}"><b>${escapeHTML(name)}</b><small>${escapeHTML(isDefault?path:g.provider)}</small></span>
      <span class="count">${count}</span>
      ${mode==='grid'?tag(people[0].status):icon('next')}
    </span>
    ${mode==='grid'?`
      <span class="scene"><canvas aria-hidden="true" data-scene="${g.idx}" width="216" height="96"></canvas>${extra}</span>
      <span class="assignments">${people.slice(0,3).map(lineItem).join('')}</span>`
      :`<span class="directory">${people.map(employee).join('')}</span>`}
  </button>`;
}
function render(){
  const d=data();
  if(!d)return;
  collect();
  overview();
  const shown=groups.filter(g=>!filter||g.staff.some(a=>a.status===filter));
  const people=members.filter(a=>!filter||a.status===filter);
  $('activity').innerHTML=activity(people.slice(0,6));
  drawAvatars($('activity'));
  $('grid').setAttribute('aria-pressed',mode==='grid');
  $('list').setAttribute('aria-pressed',mode==='list');
  const rooms=$('rooms');
  rooms.className=mode+(shown.length>4?' many':'');
  const focused=document.activeElement?.dataset.id;
  const wasRoom=rooms.contains(document.activeElement);
  rooms.innerHTML=shown.map(card).join('')||`<section class="empty panel">
    <canvas width="216" height="96" id="emptyRoom"></canvas><h2>${d.sessions.length?'조건에 맞는 부서가 없어요':'아직 출근한 직원이 없어요'}</h2>
    <p>${d.sessions.length?'다른 폴더나 상태를 선택해 보세요.':`최근 ${d.hours}시간 동안 이 폴더에 기록된 세션이 없습니다.`}</p>
    <button class="primary" id="reset">${d.sessions.length?'필터 초기화':'데모 보기'}</button></section>`;
  drawAvatars(rooms);
  if(wasRoom)rooms.querySelector(`[data-id="${focused}"]`)?.focus({preventScroll:true});
  if($('emptyRoom'))Pixels.scene($('emptyRoom'),0,[],0);
  scenes=Array.from(rooms.querySelectorAll('[data-scene]'),el=>{
    const group=shown.find(g=>g.idx===Number(el.dataset.scene));
    const people=roster(group);
    return {el,t:group.idx%4,people:people.slice(0,3)};
  });
  draw(true);
  $('stamp').textContent=`${demo?'데모 데이터':`최근 ${d.hours}시간 · 하위 폴더 포함 · ${new Date(d.now*1000).toLocaleTimeString('ko-KR')} 갱신`}`;
  $('mode').textContent=demo?'실시간 보기':'데모 보기';
  $('demo').title=$('mode').textContent;
  $('demo').hidden=offline;
  $('refresh').hidden=offline;
  $('connection').className=demo?'sample':disconnected?'lost':'online';
  $('connection').textContent=demo?'데모 모드':disconnected?'연결 끊김':auto?'실시간':'수동 갱신';
  const warnings=[];
  if(!demo&&disconnected)warnings.push('연결이 끊겨 마지막 기록을 표시합니다.'+(auto?' 자동으로 다시 연결합니다.':''));
  if(d.failures.length)warnings.push('기록을 읽지 못한 도구 · '+d.failures.join(', '));
  if(filter)warnings.push(`${labels[filter]} 직원 ${people.length}명 · 해당 부서 ${shown.length}개`);
  $('notice').hidden=!warnings.length;
  $('notice').innerHTML=escapeHTML(warnings.join('  '))+(filter?`<button id="clear">필터 해제 ${icon('close')}</button>`:'');
  if($('modal').open){
    if(selected!=null&&!$('rename'))detail(selected);
    else if($('fullFeed')){
      $('fullFeed').innerHTML=activity(people);drawAvatars($('fullFeed'));
    }
  }
}
function draw(force=false){
  if(!force&&(!motion||document.hidden||$('modal').open))return;
  for(const {el,t,people} of scenes){
    const bounds=el.getBoundingClientRect();
    if(force||(bounds.top<innerHeight&&bounds.bottom>0))Pixels.scene(el,t,people,frame);
  }
  if(motion)frame++;
}
function openDialog(title,body){
  const panel=$('content'), scroll=$('modal').scrollTop, focus=panel.contains(document.activeElement)?document.activeElement.id:'';
  panel.innerHTML=`<h2>${escapeHTML(title)}<button aria-label="닫기" class="icon" id="close">${icon('close')}</button></h2>${body}`;
  drawAvatars(panel);
  if(!$('modal').open){$('modal').showModal();$('modal').scrollTop=0}
  else{$(focus)?.focus({preventScroll:true});$('modal').scrollTop=scroll}
}
function detail(idx){
  selected=idx;
  const g=groups.find(row=>row.idx===idx);
  if(!g){openDialog('부서 정보','현재 조회 범위에서 벗어난 세션입니다.');return}
  openDialog(g.title,`<div class="meta">${providerMark(g.provider)}${g.provider}
    <button id="edit" class="control">${icon('edit')} 이름 변경</button></div>
    <div class="info"><p>${icon('folder')}${escapeHTML(data().root+(g.path==='.'?'':'/'+g.path))}</p>
    <p><code>${escapeHTML(g.id)}</code><button id="copy" class="icon" aria-label="세션 ID 복사" title="세션 ID 복사">${icon('copy')}</button></p></div>
    <h3>직원 ${g.staff.length}명</h3>
    ${g.ranked.map(employee).join('')}`);
}
function settings(){
  openDialog('오피스 설정',`<label class="option">픽셀 애니메이션<input id="motion" type="checkbox" ${motion?'checked':''}></label>
    <label class="option">4초마다 자동 갱신<input id="poll" type="checkbox" ${auto?'checked':''} ${offline?'disabled':''}></label>
    <h3>표시 기준</h3>
    <p>세션 하나가 부서 하나입니다. 팀장은 주 에이전트이고, 나머지 직원은 이 세션에서 만든 하위 에이전트입니다.</p>
    <p>${demo?'데모에는 가상의 부서와 활동이 표시됩니다.':`선택한 폴더와 하위 폴더에서 최근 ${data()?.hours||24}시간 안에 갱신된 기록을 읽습니다. 부서 이름은 브라우저에만 저장됩니다.`}</p>
    <p>작업 상태는 마지막 기록을 바탕으로 추정합니다. 응답 요청이나 종료 기록이 남지 않을 수 있습니다. 완료는 마지막 작업을 마쳤다는 뜻입니다.</p>
    <p>${data()?.tasks?'직원별 업무에는 기록된 업무명과 최근 활동이 표시됩니다. 업무명이 없을 때는 작업 대상이나 마지막 동작을 표시합니다.':'업무명과 파일명까지 보려면 서버를 <code>--tasks</code> 옵션으로 실행하세요.'}</p>
    <p class="muted">세션을 제어하거나 대화 내용과 명령어를 화면에 전송하지 않습니다.</p>`);
}
let auto=true,busy=false,toastTimer;
function toast(message){
  $('toast').textContent=message;$('toast').hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,2400);
}
async function refresh(){
  if(busy||demo){if(demo)render();return}
  busy=true;
  $('refresh').classList.add('spin');
  try{
    const res=await fetch('status',{cache:'no-store',signal:AbortSignal.timeout(15000)});
    if(!res.ok)throw Error();
    live=await res.json();disconnected=false;
  }catch{
    disconnected=true;
    if(!live&&!demo){
      $('notice').hidden=false;
      $('notice').textContent='서버에 연결할 수 없습니다. 터미널에 출력된 주소를 확인하세요.';
      $('path').textContent='연결 끊김';
    }
  }finally{
    busy=false;
    $('refresh').classList.remove('spin');
  }
  render();

}
function reset(){
  folder='.';filter='';$('providers').value='';
}
function toggleDemo(){
  demo=!demo;
  reset();
  if(!offline)history.replaceState(null,'',demo?'#demo':location.pathname);
  if(!demo&&!live){
    scenes=[];groups=[];members=[];
    $('folders').replaceChildren();$('notice').hidden=true;
    for(const id of ['rooms','activity','stats','total','stamp'])$(id).replaceChildren();
    $('connection').textContent='연결 중';$('mode').textContent='데모 보기';
    $('path').textContent='불러오는 중';
  }else render();
  if(!demo)refresh();
}
document.addEventListener('click',async event=>{
  const el=event.target.closest('button');
  if(!el)return;
  const ds=el.dataset;
  if(ds.id!=null){detail(+ds.id);$('modal').scrollTop=0;return}
  if(ds.filter){filter=filter===ds.filter?'':ds.filter;render();return}
  const g=groups.find(row=>row.idx===selected);
  switch(el.id){
    case 'grid':case 'list':mode=el.id;save('view',mode);render();break;
    case 'clear':case 'all':filter='';render();break;
    case 'reset':if(!data().sessions.length)toggleDemo();else{reset();render()}break;
    case 'refresh':await refresh();if(demo||!disconnected)toast('새로고침 완료');break;
    case 'demo':toggleDemo();break;
    case 'settings':settings();break;
    case 'expand':
      openDialog('최근 활동',`<div id="fullFeed">${activity(members.filter(a=>!filter||a.status===filter))}</div>`);break;
    case 'close':$('modal').close();break;
    case 'copy':
      try{await navigator.clipboard.writeText(g.id);el.textContent='복사됨'}
      catch{getSelection().selectAllChildren($('content').querySelector('code'))}
      break;
    case 'edit':
      openDialog('부서 이름 변경',`<form id="rename"><input id="alias" aria-label="부서 이름" maxlength="36" value="${escapeHTML(g.title)}"><button class="primary">저장</button></form>
        <p class="muted">이 브라우저에 저장됩니다. 비워 두면 기본 이름으로 돌아갑니다.</p>`);
      $('alias').select();
      $('rename').onsubmit=e=>{
        e.preventDefault();
        save(g.key,$('alias').value.trim());
        render();detail(g.idx);
      };
      break;
  }
});
$('modal').addEventListener('close',()=>selected=null);
$('modal').addEventListener('click',e=>{if(e.target===$('modal'))$('modal').close()});
document.addEventListener('change',e=>{
  switch(e.target.id){
    case 'motion':motion=e.target.checked;save('motion',motion?'on':'off');break;
    case 'poll':auto=e.target.checked;refresh();break;
    case 'providers':filter='';render();break;
    case 'folders':folder=e.target.value;filter='';render();break;
  }
});
setInterval(()=>draw(),150);
setInterval(()=>{if(auto&&!document.hidden&&!demo)refresh()},4000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&auto&&!demo)refresh()});
refresh();
