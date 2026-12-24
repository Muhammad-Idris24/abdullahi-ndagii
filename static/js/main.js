/* Abdullahi Ndagi Adamu — Portfolio. The site works without this file. */
(function () {
  'use strict';

  var doc = document;

  try { sessionStorage.setItem('ana_intro_seen_v1', '1'); } catch (e) {}

  // Mobile menu
  var header = doc.querySelector('.site-header');
  var toggle = doc.querySelector('.nav-toggle');
  var nav = doc.getElementById('primary-nav');

  function setOpen(open) {
    toggle.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('is-open', open);
    header.classList.toggle('is-open', open);
    doc.body.classList.toggle('nav-open', open);
  }
  toggle.addEventListener('click', function () {
    setOpen(toggle.getAttribute('aria-expanded') !== 'true');
  });
  doc.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && nav.classList.contains('is-open')) {
      setOpen(false);
      toggle.focus();
    }
  });
  // Keep keyboard focus out of the page hidden behind the open menu
  header.addEventListener('focusout', function (e) {
    if (nav.classList.contains('is-open') && e.relatedTarget && !header.contains(e.relatedTarget)) setOpen(false);
  });
  matchMedia('(min-width: 900px)').addEventListener('change', function () { setOpen(false); });
  window.addEventListener('pageshow', function (e) { if (e.persisted) setOpen(false); });

  // Header line once the page has moved
  function onScroll() { header.classList.toggle('is-scrolled', window.scrollY > 4); }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // Full-screen artwork
  var lightbox = doc.querySelector('.lightbox');
  var zoom = doc.querySelector('.artwork-zoom');
  if (lightbox && zoom && lightbox.showModal) {
    zoom.addEventListener('click', function () { lightbox.showModal(); });
    lightbox.addEventListener('click', function () { lightbox.close(); });
  }

  // Share: the device share sheet where there is one, otherwise copy the link
  var share = doc.querySelector('[data-share]');
  if (share && (navigator.share || navigator.clipboard)) {
    var status = doc.querySelector('.share-status');
    share.hidden = false;
    share.addEventListener('click', function () {
      if (navigator.share) {
        navigator.share({ title: doc.title, url: location.href }).catch(function () {});
        return;
      }
      navigator.clipboard.writeText(location.href).then(
        function () { status.textContent = 'Link copied'; },
        function () { status.textContent = 'Copy the link from the address bar'; }
      );
    });
  }

  // Fade in items that start below the first screen
  if ('IntersectionObserver' in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      });
    }, { rootMargin: '0px 0px -5% 0px' });
    doc.querySelectorAll('.work, .exhibition-item, .feature-grid, .cv-block').forEach(function (el) {
      if (el.getBoundingClientRect().top < window.innerHeight) return;
      el.classList.add('reveal');
      observer.observe(el);
    });
  }
})();
