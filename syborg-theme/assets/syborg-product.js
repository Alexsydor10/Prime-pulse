(()=>{
  const money=c=>'$'+(c/100).toFixed(2);
  document.querySelectorAll('[data-sp]').forEach(root=>{
    const form=root.querySelector('form'),qty=root.querySelector('[data-qty]'),price=root.querySelector('[data-total]'),msg=root.querySelector('[data-msg]');
    const unit=()=>+form.querySelector('input[name=id]:checked').dataset.price;
    const sync=()=>{qty.value=Math.max(1,Math.min(99,+qty.value||1));price.textContent=money(unit()*qty.value)};
    form.addEventListener('change',sync);
    root.querySelectorAll('[data-step]').forEach(b=>b.addEventListener('click',()=>{qty.value=(+qty.value||1)+ +b.dataset.step;sync()}));
    qty.addEventListener('input',sync);sync();
    // Real Shopify add-to-cart; falls back to normal form post if the AJAX call fails.
    form.addEventListener('submit',async e=>{
      if(!form.action.includes('/cart/add'))return;
      e.preventDefault();const btn=form.querySelector('[type=submit]');btn.disabled=true;
      try{
        const r=await fetch('/cart/add.js',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:+form.querySelector('input[name=id]:checked').value,quantity:+qty.value})});
        if(!r.ok)throw 0;msg.textContent='Added to cart ✓';
        document.dispatchEvent(new CustomEvent('cart:update',{bubbles:true}));
        setTimeout(()=>location.assign('/cart'),600);
      }catch(_){form.submit()}finally{btn.disabled=false}
    });
  });
})();
