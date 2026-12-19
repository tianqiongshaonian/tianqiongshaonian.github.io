// 管理系统式左侧导航：桌面固定显示，移动端以抽屉方式打开
(function () {
  const toggle = document.getElementById('siteNavToggle');
  const sidebar = document.getElementById('siteSidebar');
  const backdrop = document.getElementById('siteSidebarBackdrop');
  const closeButton = document.getElementById('siteSidebarClose');
  if (!toggle || !sidebar) return;

  function setOpen(open) {
    sidebar.classList.toggle('is-open', open);
    if (backdrop) backdrop.classList.toggle('is-open', open);
    document.body.classList.toggle('sidebar-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? '关闭导航菜单' : '打开导航菜单');
    const icon = toggle.querySelector('i');
    if (icon) {
      icon.className = open ? 'fa-solid fa-xmark' : 'fa-solid fa-bars';
    }
  }

  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    setOpen(!sidebar.classList.contains('is-open'));
  });

  if (closeButton) {
    closeButton.addEventListener('click', () => setOpen(false));
  }

  if (backdrop) {
    backdrop.addEventListener('click', () => setOpen(false));
  }

  sidebar.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => setOpen(false));
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') setOpen(false);
  });

  window.addEventListener('resize', () => {
    if (window.innerWidth > 1023) setOpen(false);
  });
})();
