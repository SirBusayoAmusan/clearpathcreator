(function(){
'use strict';
var d=document,w=window,B=d.body,fine=matchMedia('(pointer:fine)').matches,reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
B.classList.remove('nojs');
function $(s,c){return (c||d).querySelector(s)}function $$(s,c){return [].slice.call((c||d).querySelectorAll(s))}
/* ---------- page transition curtain ---------- */
var cur=$('.curtain');
if(!cur){cur=d.createElement('div');cur.className='curtain out';cur.innerHTML='<i></i><i></i><i></i><i></i><em></em>';B.appendChild(cur)}
requestAnimationFrame(function(){requestAnimationFrame(function(){cur.classList.add('out')})});
setTimeout(function(){cur.classList.remove('out');cur.style.visibility='hidden'},1600);
w.addEventListener('pageshow',function(e){if(e.persisted){cur.className='curtain';cur.style.visibility='hidden'}});
d.addEventListener('click',function(e){
 var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;var h=a.getAttribute('href');
 if(!h||h[0]==='#'||a.target==='_blank'||/^(mailto:|tel:|https?:)/.test(h)&&a.host!==location.host||e.metaKey||e.ctrlKey||e.shiftKey||reduce)return;
 if(h.indexOf('#')>-1&&a.pathname===location.pathname)return;
 e.preventDefault();go(a.href,a.getAttribute('data-t'))});
function go(url,label){var em=$('em',cur);em.textContent=label||'';cur.style.visibility='visible';cur.className='curtain in';void cur.offsetWidth;cur.classList.add('go');setTimeout(function(){location.href=url},780)}
w.CPgo=go;
/* ---------- cursor ---------- */
if(fine&&!reduce){
 var c1=d.createElement('div'),c2=d.createElement('div');c1.className='cur';c2.className='cur-r';B.appendChild(c1);B.appendChild(c2);B.classList.add('has-cur');
 var x=0,y=0,rx=0,ry=0,seen=false;
 d.addEventListener('mousemove',function(e){x=e.clientX;y=e.clientY;if(!seen){seen=true;rx=x;ry=y;c1.classList.add('on');c2.classList.add('on')}});
 d.addEventListener('mouseleave',function(){c1.classList.remove('on');c2.classList.remove('on')});
 (function loop(){rx+=(x-rx)*.16;ry+=(y-ry)*.16;c1.style.transform='translate('+x+'px,'+y+'px)';c2.style.transform='translate('+rx+'px,'+ry+'px)';requestAnimationFrame(loop)})();
 d.addEventListener('mouseover',function(e){var t=e.target.closest&&e.target.closest('[data-cursor],a,button,summary,.opt');c2.classList.remove('big','link');c2.textContent='';if(!t)return;var l=t.getAttribute&&t.getAttribute('data-cursor');if(l){c2.classList.add('big');c2.textContent=l}else c2.classList.add('link')});
}
/* ---------- nav ---------- */
var nav=$('.nav'),lastY=0;
/* ---------- word split (kinetic type) ---------- */
(function(){function sp(node,c){[].slice.call(node.childNodes).forEach(function(n){if(n.nodeType===3){var f=d.createDocumentFragment();n.nodeValue.split(/(\s+)/).forEach(function(p){if(!p)return;if(/^\s+$/.test(p)){f.appendChild(d.createTextNode(' '));return}var s=d.createElement('span');s.className='kw';s.style.setProperty('--w',c.i++);s.textContent=p;f.appendChild(s)});node.replaceChild(f,n)}else if(n.nodeType===1&&n.tagName!=='BR')sp(n,c)})}
$$('.h2,.hh').forEach(function(hd){var c={i:0};$$('.mask>span,.ln>span',hd).forEach(function(el){sp(el,c)})});
requestAnimationFrame(function(){$$('.hh').forEach(function(x){x.classList.add('go')})})})();
/* ---------- reveal ---------- */
var io='IntersectionObserver' in w?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.14,rootMargin:'0px 0px -6% 0px'}):null;
$$('.rv,.mask').forEach(function(el){io?io.observe(el):el.classList.add('in')});
var wio='IntersectionObserver' in w?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');wio.unobserve(e.target)}})},{threshold:.01,rootMargin:'0px 0px -12% 0px'}):null;
$$('.wipe').forEach(function(el){wio?wio.observe(el):el.classList.add('in')});
/* ---------- counters ---------- */
var cio=new IntersectionObserver(function(es){es.forEach(function(e){if(!e.isIntersecting)return;cio.unobserve(e.target);var el=e.target,to=+el.getAttribute('data-count'),pre=el.getAttribute('data-pre')||'',suf=el.getAttribute('data-suf')||'',dec=+(el.getAttribute('data-dec')||0),t0=performance.now(),dur=1800;
 (function f(t){var p=Math.min(1,(t-t0)/dur),v=to*(1-Math.pow(1-p,4));el.textContent=pre+v.toLocaleString('en-US',{minimumFractionDigits:dec,maximumFractionDigits:dec})+suf;if(p<1)requestAnimationFrame(f)})(t0)})},{threshold:.5});
$$('[data-count]').forEach(function(el){cio.observe(el)});
/* ---------- parallax + scroll state ---------- */
var px=$$('[data-px]'),bars=$('.tline'),secs=$$('[data-sec]'),tc=$('.tc'),tn=$('.tn'),tr=$('.tr b'),ticking=false;
function onScroll(){var y=w.scrollY,vh=w.innerHeight,H=d.documentElement.scrollHeight-vh;
 if(nav){nav.classList.toggle('solid',y>40);nav.classList.toggle('hide',y>lastY&&y>400);lastY=y}
 if(!reduce)px.forEach(function(el){var r=el.getBoundingClientRect();if(r.bottom<-200||r.top>vh+200)return;var s=+el.getAttribute('data-px'),m=(r.top+r.height/2-vh/2);el.style.transform='translate3d(0,'+(m*s*-1).toFixed(1)+'px,0)'+(el.getAttribute('data-rot')?' rotate('+(m*.01*+el.getAttribute('data-rot')).toFixed(2)+'deg)':'')});
 if(tr&&H>0){var p=Math.min(1,y/H);tr.parentNode.style.setProperty('--w',(p*100).toFixed(2)+'%');tr.style.width=(p*100).toFixed(2)+'%';var sec=Math.round(p*(secs.length?1:0)*600);if(tc)tc.textContent='00:'+('0'+Math.floor(p*59)).slice(-2)+':'+('0'+Math.floor((p*59*100)%100)).slice(-2);
  var name='';secs.forEach(function(s){if(s.getBoundingClientRect().top<vh*.5)name=s.getAttribute('data-sec')});if(tn)tn.textContent=name}
 if(bars){var by=vh-18,on=false;$$('.dk').forEach(function(e){var r=e.getBoundingClientRect();if(r.top<=by&&r.bottom>=by)on=true});bars.classList.toggle('ondk',on)}
 ticking=false}
w.addEventListener('scroll',function(){if(!ticking){ticking=true;requestAnimationFrame(onScroll)}},{passive:true});onScroll();
/* ---------- hero mouse parallax ---------- */
var st=$('.hero .stage'),hb=$('.hero .bg');
if(st&&fine&&!reduce){d.addEventListener('mousemove',function(e){var nx=e.clientX/w.innerWidth-.5,ny=e.clientY/w.innerHeight-.5;
 $$('[data-m]',st).forEach(function(el){var k=+el.getAttribute('data-m');el.style.transform='translate3d('+(nx*k*-1).toFixed(1)+'px,'+(ny*k*-1).toFixed(1)+'px,0)'});if(hb)hb.style.transform='translate3d('+(nx*-24).toFixed(1)+'px,'+(ny*-16).toFixed(1)+'px,0) scale(1.04)'})}
/* ---------- magnetic buttons + tilt ---------- */
if(fine&&!reduce){
 $$('.btn,[data-mag]').forEach(function(b){b.addEventListener('mousemove',function(e){var r=b.getBoundingClientRect();b.style.transform='translate('+((e.clientX-r.left-r.width/2)*.22).toFixed(1)+'px,'+((e.clientY-r.top-r.height/2)*.3).toFixed(1)+'px)'});b.addEventListener('mouseleave',function(){b.style.transform=''})});
 $$('[data-tilt]').forEach(function(t){t.addEventListener('mousemove',function(e){var r=t.getBoundingClientRect(),nx=(e.clientX-r.left)/r.width-.5,ny=(e.clientY-r.top)/r.height-.5;t.style.transform='perspective(900px) rotateY('+(nx*10).toFixed(2)+'deg) rotateX('+(ny*-10).toFixed(2)+'deg) translateZ(0)'});t.addEventListener('mouseleave',function(){t.style.transform=''})})}
/* ---------- helpers for funnel ---------- */
w.CPq=function(k){return new URLSearchParams(location.search).get(k)};
w.CPapi=function(path,body){return fetch((w.CP&&CP.api||'/api')+path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}).then(function(r){return r.json().catch(function(){return {}}).then(function(j){j._ok=r.ok;j._s=r.status;return j})})};
w.CPstore=function(k,v){try{if(v===undefined)return JSON.parse(sessionStorage.getItem(k)||localStorage.getItem(k)||'null');var s=JSON.stringify(v);sessionStorage.setItem(k,s);localStorage.setItem(k,s)}catch(e){return null}};
})();
