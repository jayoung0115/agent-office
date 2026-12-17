// Original pixel art, drawn on a 216 by 96 grid.
const Pixels = (() => {
  const ink = '#45394b', light = '#fffcdf', wood = '#ca8152', edge = '#875446';
  const themes = [
    ['#afdbce','#c0e7d6','#89bfb4','#65988d','#6aa497','#427e77','#d3e6aa'],
    ['#f4c6a9','#ffdab5','#e8a181','#c98170','#e99266','#b3614e','#ffdf8c'],
    ['#bcc9ee','#d3d9fa','#9eaddb','#838dbd','#9584cd','#685b9b','#ebb6d2'],
    ['#f4d99e','#ffe6b0','#e6bd80','#bd915e','#719fc0','#486793','#c9e0cc']
  ];
  const styles = [
    ['#534050','#342d41','#85626a','#6d98f0','#4457a8'],
    ['#ba6141','#793b36','#f69961','#f5ae41','#b96c2c'],
    ['#45445b','#2b2b40','#706885','#61bc97','#338079'],
    ['#885039','#543037','#bc7958','#ef8066','#aa4652'],
    ['#e4ac52','#b26237','#ffe18b','#ab8ae6','#6e51a2'],
    ['#3d4054','#26273b','#70677c','#4fb2c0','#356389'],
    ['#9667a7','#633f75','#c18ac2','#ed8596','#a64673'],
    ['#694139','#422e36','#a8654d','#84b365','#4c8052']
  ];
  let ctx;
  function r(x,y,w,h,c) { ctx.fillStyle=c; ctx.fillRect(x,y,w,h); }
  function box(x,y,w,h,c,b=ink) {
    r(x,y,w,h,b); r(x+1,y+1,w-2,h-2,c);
  }
  function round(x,y,w,h,c,b=ink) {
    r(x+2,y,w-4,h,b);r(x,y+2,w,h-4,b);r(x+1,y+1,w-2,h-2,b);
    r(x+2,y+1,w-4,h-2,c);r(x+1,y+2,w-2,h-4,c);
  }
  function sprite(x,y,rows,colors) {
    rows.forEach((line,i)=>[...line].forEach((k,j)=>{
      if(colors[k])r(x+j,y+i,1,1,colors[k]);
    }));
  }
  function plant(x,y,big=false) {
    if(big) {
      r(x-8,y-2,17,3,'#ad715655');
      box(x-5,y-12,11,12,'#ffdeb0',edge);r(x+2,y-10,3,9,'#de906d');
      box(x-6,y-13,13,4,'#fff2c6',edge);
      r(x,y-30,1,17,'#477155');
      for (const [i,j] of [[0,-33],[-5,-29],[4,-28],[-4,-23],[5,-21],[-3,-19]]) {
        r(x+i-(i>0?3:1),y+j+4,5,2,'#467a50');
        round(x+i-4,y+j,8,7,'#65a654','#3e6b52');
        r(x+i-2,y+j+1,4,2,'#a8d765');r(x+i-3,y+j+2,2,2,'#98c95b');
      }
    } else {
      sprite(x-5,y-12,['.....a.....','..a.aba....','.abaaba.aa.','.acabbabca.','..acbbaba..','...abbba...','.ddddddddd.','.deeeeeeed.','..dfffffd..','..defggfd..','..defggfd..','...ddddd...'],
        {a:'#366653',b:'#70a64a',c:'#b8df70',d:edge,e:light,f:'#f4a779',g:'#e58256'});
    }
  }
  function books(x,y,n) {
    const colors=['#df7959','#4c9996','#e8ae53','#8187bf','#e5dbb2'];
    for(let i=0;i<n;i++){
      const h=7+(i*7)%4;
      box(x+i*3,y-h,4,h,colors[i%5],'#765353');
      r(x+i*3+1,y-h+2,2,1,light);
    }
  }
  function shelf(x,y) {
    r(x+2,y+3,36,2,'#69505832');
    box(x,y,39,4,'#e9a563',edge);r(x+1,y+1,37,1,'#ffd392');
    r(x+4,y+4,2,3,edge);r(x+33,y+4,2,3,edge);
    books(x+3,y,5); plant(x+30,y);
    r(x+35,y-6,1,12,'#48795c');r(x+36,y+3,2,3,'#538849');r(x+34,y+6,2,3,'#759f4b');
  }
  function windowArt(x,y,p,t) {
    const sky = ['#95d8f2','#ffc994','#99cef0','#a7dcf6'][t];
    r(x+1,y+2,55,32,p[2]);
    box(x,y,54,32,'#fff2d1','#86665b');
    box(x+2,y+2,50,28,sky,'#af9279');
    r(x+3,y+14,48,15,t===1?'#ffdb9c':'#c6e7fa');
    for(const [u,v] of [[6,10],[32,7],[22,16]]) {
      r(x+u,y+v,13,2,light);r(x+u+3,y+v-2,7,2,light);r(x+u+5,y+v-3,3,1,light);
    }
    for(let i=0;i<8;i++){
      const h=6+(i*7+t*4)%10, a=x+3+i*6;
      r(a,y+29-h,6,h,i%2?'#8aacc9':'#a2bed6');
      for(let j=2;j<h-1;j+=4)r(a+2,y+29-h+j,2,2,'#d4e7ed');
    }
    for(let i=0;i<8;i++){
      const h=3+(i*3+t)%5;
      r(x+3+i*6,y+29-h,6,h,'#70b19a');r(x+4+i*6,y+28-h,4,2,'#9ecd88');
    }
    r(x+3,y+14,48,2,'#fff6d6');r(x+26,y+2,2,28,'#fff6d6');
    for(const a of [x-1,x+48]){
      box(a,y,7,26,p[4],p[5]);r(a+1,y+1,2,24,p[6]);r(a+4,y+2,1,23,p[5]);
      r(a-1,y+16,9,2,p[5]);
    }
    box(x-3,y+30,60,4,'#fff1cd','#906b57');
    box(x-3,y-2,60,4,'#ffe2a2','#8d6651');
  }
  function clock(x,y) {
    round(x,y,13,13,'#fff7d9','#78545b');r(x+6,y+2,1,5,ink);
    r(x+7,y+7,2,1,ink);r(x+9,y+8,1,1,ink);
    r(x+2,y+6,1,1,wood);r(x+6,y+10,1,1,wood);r(x+10,y+6,1,1,wood);
  }
  function picture(x,y,t) {
    box(x,y,19,21,'#fff1c9',edge);r(x+2,y+2,15,16,'#8dcad8');
    r(x+10,y+4,4,4,'#ffdd64');
    for(let i=0;i<7;i++)r(x+2+i,y+13-i,1,5+i,'#609d80');
    for(let i=0;i<8;i++)r(x+9+i,y+8+i,1,10-i,'#609d80');
    for(let i=0;i<6;i++)r(x+11+i,y+15-i,1,3+i,t?'#648099':'#478470');
  }
  function board(x,y) {
    box(x,y,32,20,'#ffda93','#896353');
    box(x+1,y+1,30,18,'#cb8659','#eab572');
    for (const [u,v,c] of [[4,5,light],[12,3,'#ffefa1'],[21,6,'#c4ecd6'],[10,11,'#ffacab']]){
      r(x+u,y+v,7,6,c);r(x+u+3,y+v-1,1,2,'#a64844');r(x+u+1,y+v+2,4,1,'#99665577');
    }
  }
  function cabinet(x,y,t) {
    r(x-1,y,28,2,'#78555055');box(x,y-20,26,21,'#c68153',edge);
    box(x-1,y-22,28,4,'#ffd59c',edge);
    for(let i=0;i<2;i++){
      box(x+2,y-17+i*8,22,8,'#edac70',edge);r(x+10,y-15+i*8,6,2,edge);
    }
    if(t%2)books(x+2,y-22,4);
    plant(x+(t%2?20:12),y-22);
  }
  function background(t) {
    const p=themes[t];
    r(0,0,216,96,p[0]);
    for(let i=0;i<216;i+=8)r(i,0,2,46,p[1]);
    r(0,39,216,5,p[2]);r(0,40,216,1,p[1]);r(0,44,216,1,p[3]);
    for(let i=0;i<7;i++){
      const y=45+i*8;
      r(0,y,216,8,['#edb97f','#edbb86','#e6ab76','#f4c88b'][i%4]);
      r(0,y,216,1,'#d79968');r(0,y+1,216,1,'#ffda99');
      for(let j=-1;j<6;j++){
        const x=j*44+(i*17)%44;
        r(x,y,1,8,'#d59969'); r(x+4,y+5,9,1,'#ce8b6044');r(x+22,y+3,15,1,'#fff4bb55');
      }
    }
    r(0,45,216,3,'#89534a25');
    const wx=[30,131,81,41][t];
    windowArt(wx,4,p,t);
    for(let i=0;i<40;i++)r(wx-1-i,45+i,49,1,'#fff6b92a');
    switch(t) {
      case 0: clock(7,9); shelf(104,18);board(162,10);break;
      case 1: shelf(9,19);picture(62,7,t);clock(99,8);break;
      case 2: board(14,10);clock(55,7);shelf(163,18);break;
      case 3: picture(9,7,t);board(111,9);shelf(164,18);break;
    }
    cabinet(t%2?5:184,58,t);
    plant(t%2?204:11,65,true);
    round(21,60,173,29,p[4],p[5]);round(24,62,167,25,p[4],p[6]);
    for(let i=0;i<11;i++){
      r(19,63+i*2,2,1,p[6]);r(195,63+i*2,2,1,p[6]);
    }
  }
  function face(x,y,n,blink) {
    const [hair,shade,shine,shirt]=styles[n%8];
    const skin=n%4===3?'#dd976e':'#ffcea0';
    if(n%3===1) {
      round(x-12,y-2,9,9,hair,shade);round(x-10,y+7,20,13,hair,shade);
      r(x-9,y+1,5,1,shine);r(x-8,y+2,3,1,shine);
    }
    round(x-10,y+1,21,15,hair,shade);round(x-8,y-1,17,10,hair,shade);
    r(x-7,y+1,15,6,hair);
    round(x-8,y+6,17,13,skin,shade);
    r(x-6,y+17,13,1,'#e69d79');
    r(x-8,y+4,17,4,hair);
    for(const a of [-7,-6,-5,-1,0,5,6,7]){
      r(x+a,y+7,1,Math.abs(a)%3+1,hair);
    }
    r(x-7,y+3,4,1,shine);r(x-5,y+2,6,1,shine);r(x+3,y+3,3,1,shine);
    if(n%3===0){
      r(x+5,y-2,2,3,shade);r(x+7,y-3,1,2,shade);r(x-8,y+6,3,5,hair);
    }
    for(const a of [-4,3]){
      r(x+a,y+(blink?13:11),2,blink?1:3,'#372e41');
      r(x+(a<0?-6:5),y+14,2,1,'#ec8469');
      if(n%4===2) {
        r(x+a-1,y+10,5,1,ink);r(x+a-1,y+14,5,1,ink);
        r(x+a-2,y+11,1,3,ink);r(x+a+3,y+11,1,3,ink);
      }
    }
    r(x-1,y+15,3,1,'#934e48');
    if(n%4===0 || n%4===1){
      for(const a of [-11,8])round(x+a,y+9,4,6,shirt);
      r(x-9,y+5,1,5,ink);r(x+9,y+5,1,5,ink);
      r(x+6,y+15,4,1,ink);r(x+4,y+16,3,1,ink);
    }
  }
  function bubble(x,y,s,f) {
    const c={working:'#468a79',idle:'#63648c',waiting:'#e06622',done:'#32a36f',unknown:'#727078',error:'#da465a'}[s];
    round(x,y,16,13,s==='waiting'?'#ffec96':'#fffdf2',ink);
    r(x+3,y+12,4,2,ink);r(x+3,y+14,2,1,ink);r(x+4,y+12,2,1,light);
    if(s==='working'){
      for(let i=0;i<3;i++)r(x+3+4*i,y+6-(f%6===2*i?2:0),2,2,c);
    }else{
      const mark={
        waiting:['..##..','..##..','..##..','..##..','......','..##..','..##..'],
        error:['##..##','######','.####.','.####.','######','##..##'],
        unknown:['.####.','##..##','....##','..###.','..##..','......','..##..'],
        idle:['######','....##','...##.','..##..','.##...','######'],
        done:['......#','.....##','#...##.','##.##..','.###...','..#....']
      };
      sprite(x+5,y+3,mark[s],{'#':c});
    }
  }
  function desk(x,n,s,f) {
    const [, , ,shirt,trim]=styles[n%8], work=s==='working';
    const flip=n%2?-1:1;
    const u=x-6*flip;
    const dy=Number(f%14<5);
    round(x-24,76,49,7,'#49344732','#49344718');
    round(u-10,46,21,23,trim);
    r(u-1,68,3,11,ink);r(u-8,78,17,2,ink);
    r(u-9,79,3,2,ink);r(u+7,79,3,2,ink);
    for(const q of [-6,2])box(u+q,69,5,8,'#384268');
    round(u-8,49,17,16,shirt); r(u-1,51,2,9,light);
    face(u,33+dy,n,s==='idle'||f%31===2);
    bubble(u+6,18+Number(f%12<5),s,f);
    for(const q of [-21,16]){
      box(x+q,65,6,16,'#b9754f',ink);r(x+q+1,73,2,7,'#e9a464');
    }
    box(x-23,63,47,9,'#cc804c');
    r(x-22,67,45,2,'#f4a85e');
    box(x-24,58,49,9,'#ffd893');r(x-23,59,47,1,light);
    r(x-23,65,47,1,'#eba665');
    box(u-7,61,16,4,'#e3decd');
    for(let i=0;i<5;i++)r(u-6+i*3,62,2,1,'#807285');
    for(const a of [-1,1]){
      const h=work&&f%2===(a+1)/2?1:0;
      round(u+a*6-2,55+h,6,6,shirt);
      round(u+a*5-2,58+h,5,4,'#ffca94');
    }
    const m=x+flip*12;
    box(m-2,57,5,6,'#78738d');r(m-6,62,13,2,ink);
    round(m-10,46,21,14,'#645f79');r(m-8,48,17,10,'#282e4a');
    for(let i=0;i<4;i++){
      r(m-6+(i%2)*2,49+i*2,work?3+(f+i*3)%9:7,1,
        work?['#88dae1','#f6bd71','#b6ee8f','#ad9ee6'][i]:'#747593');
    }
    r(m+6,59,2,1,work?'#9ff798':'#ffb688');
    if(n%3===2)plant(x-flip*19,63);
    else{
      const k=x-flip*19;
      box(k-4,57,4,4,light);box(k-2,56,6,7,'#fff7c4');r(k-1,57,4,1,'#8b5945');
      r(k+1,52-f%4,1,3,'#ffffffad');r(k,51-f%4,1,1,'#ffffffad');
    }
  }
  function cat(x,y,f) {
    const color={a:'#62423f',b:'#ed9449',c:'#ffe7b0',d:'#c66438'};
    r(x-2,y+10,22,2,'#80543e55');
    sprite(x,y,['.a....a............','.aa..aa...aaaaaa...', '.abaaaabaaaabbbbaaa.', 'abbbbbbbbabdbbdbbba','abdbdbbbbbbdabdbbba','abbbbbbbbbbbbbbbbba','abaabbaabbbbbbbbbba','acccbcccbabbbbbbbba','.accccccaaccccccca.','..aaaaaa.aaaaaaaa..'],color);
    r(x+17,y+6,4,2,color.a);r(x+19,y+5,2,2,color.b);
    r(x+20,y+2+(f%10<5?1:0),2,4,color.a);
  }
  function couch(x,p) {
    round(x,52,43,24,p[5]);round(x+2,54,39,13,p[4]);
    round(x+3,65,37,7,p[6]);round(x-1,61,7,14,p[4]);round(x+37,61,7,14,p[4]);
    round(x+9,56,10,10,'#ffe599',edge);
    r(x+3,76,4,2,ink);r(x+36,76,4,2,ink);
  }
  function scene(el,t,people,frame) {
    ctx=el.getContext('2d');
    background(t);
    const seats=people.length>=3?[49,108,167]:people.length===2?[67,149]:[108];
    if(people.length<=1){couch(27,themes[t]);plant(161,80,true);}
    if(people.length===2)plant(107,77,true);
    seats.forEach((x,i)=>{
      const a=people[i];
      if(a)desk(x,a.look,a.status,frame+a.look*7);
    });
    if(t===0||t===3||people.length===1)cat(people.length===1?45:190,82,frame);
    else plant(t===1?12:204,91);
  }
  function avatar(el,i) {
    ctx=el.getContext('2d');
    round(7,23,17,14,styles[i%8][3]);
    face(15,6,i,false);
  }
  return {scene,avatar};
})();
