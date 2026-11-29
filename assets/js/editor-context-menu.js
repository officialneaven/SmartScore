/* Reusable keyboard-accessible menu; all score mutations are supplied by the editor. */
window.ScoreContextMenu = class {
  constructor() {
    this.host=document.createElement('div');this.host.className='editor-context-menu';
    this.host.setAttribute('role','menu');this.host.hidden=true;document.body.append(this.host);
    document.addEventListener('pointerdown',event=>{if(!this.host.contains(event.target))this.close(false)},true);
    document.addEventListener('keydown',event=>{
      if(this.host.hidden)return;
      if(event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();this.close();return}
      const buttons=[...this.host.querySelectorAll('button:not(:disabled)')],index=buttons.indexOf(document.activeElement);
      if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)&&buttons.length){
        event.preventDefault();const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+(event.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length;buttons[next].focus();
      }
      if(event.key==='Tab')this.close(false);
    },true);
    window.addEventListener('resize',()=>this.close(false));
  }
  close(focus=true){const wasOpen=!this.host.hidden;this.host.hidden=true;if(wasOpen&&focus&&this.origin?.isConnected)this.origin.focus({preventScroll:true})}
  open(x,y,title,items,origin=document.activeElement){
    this.origin=origin;this.host.replaceChildren();this.host.hidden=false;
    this.host.setAttribute('aria-label',title);const heading=document.createElement('strong');heading.textContent=title;this.host.append(heading);
    for(const item of items){
      if(item.heading){const text=document.createElement('span');text.className='editor-menu-heading';text.textContent=item.heading;this.host.append(text);continue}
      const button=document.createElement('button');button.type='button';button.setAttribute('role','menuitem');button.textContent=item.label;button.disabled=!!item.disabled;if(item.title)button.title=item.title;
      button.onclick=()=>{this.close(false);item.run?.()};this.host.append(button);
    }
    const box=this.host.getBoundingClientRect();this.host.style.left=`${Math.max(8,Math.min(innerWidth-box.width-8,x))}px`;this.host.style.top=`${Math.max(8,Math.min(innerHeight-box.height-8,y))}px`;
    this.host.querySelector('button:not(:disabled)')?.focus({preventScroll:true});
  }
};
