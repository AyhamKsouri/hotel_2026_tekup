(function(){
  // menu du site sur petit écran
  var nav=document.getElementById('siteNav');
  document.querySelectorAll('[data-site-menu]').forEach(function(b){
    b.addEventListener('click',function(){ if(nav) nav.classList.toggle('open'); });
  });
  // afficher / masquer le mot de passe
  document.querySelectorAll('[data-toggle-pass]').forEach(function(b){
    b.addEventListener('click',function(){
      var i=b.closest('.input-group').querySelector('input');
      i.type=i.type==='password'?'text':'password';
      b.querySelector('i').className='bi '+(i.type==='password'?'bi-eye':'bi-eye-slash');
      b.setAttribute('aria-label',i.type==='password'?'Afficher le mot de passe':'Masquer le mot de passe');
    });
  });
})();
