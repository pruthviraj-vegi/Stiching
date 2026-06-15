/**
 * Stitchy — Mobile Navigation
 * Builds a collapsible sidebar menu from the desktop .nav-bar.
 * Vanilla JS — no frameworks, no dependencies.
 */
(function () {
    'use strict';

    const BREAKPOINT = 1024;
    let sidebarNav = null;
    let overlay = null;
    let hamburgerBtn = null;

    function init() {
        hamburgerBtn = document.querySelector('.hamburger-btn');
        if (!hamburgerBtn) return;

        buildSidebar();
        bindEvents();
    }

    function buildSidebar() {
        var navBar = document.querySelector('.nav-bar');
        if (!navBar) return;

        overlay = document.createElement('div');
        overlay.className = 'sidebar-overlay';

        sidebarNav = document.createElement('nav');
        sidebarNav.className = 'sidebar-nav';
        sidebarNav.setAttribute('aria-label', 'Mobile navigation');

        /* Header */
        var header = document.createElement('div');
        header.className = 'sidebar-nav-header';
        header.innerHTML =
            '<svg class="sidebar-logo-icon" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
            '<circle cx="6" cy="6" r="3"></circle>' +
            '<circle cx="6" cy="18" r="3"></circle>' +
            '<line x1="20" y1="4" x2="8.12" y2="15.88"></line>' +
            '<line x1="14.47" y1="14.48" x2="20" y2="20"></line>' +
            '<line x1="8.12" y1="8.12" x2="12" y2="12"></line>' +
            '</svg>' +
            '<span class="sidebar-logo-text">Stitchy</span>';
        sidebarNav.appendChild(header);

        /* Links container */
        var linksContainer = document.createElement('div');
        linksContainer.className = 'sidebar-nav-links';

        /* Parse nav-bar children into sidebar links */
        var navChildren = navBar.children;
        for (var i = 0; i < navChildren.length; i++) {
            var child = navChildren[i];

            /* Dropdown */
            if (child.classList.contains('dropdown')) {
                var dropdown = buildSidebarDropdown(child);
                if (dropdown) {
                    linksContainer.appendChild(dropdown);
                }
                continue;
            }

            /* Regular link (anchor) */
            if (child.tagName === 'A' && child.classList.contains('nav-link')) {
                var link = document.createElement('a');
                link.className = 'sidebar-nav-link';
                link.href = child.href;
                link.textContent = child.textContent.trim();
                if (child.classList.contains('active')) {
                    link.classList.add('active');
                }
                linksContainer.appendChild(link);
            }
        }

        sidebarNav.appendChild(linksContainer);

        /* Footer — user info + logout */
        var footer = document.createElement('div');
        footer.className = 'sidebar-nav-footer';

        var avatarEl = document.querySelector('.top-bar .avatar');
        var logoutForm = document.querySelector('.top-bar form');

        var avatarLetter = '';
        if (avatarEl) {
            avatarLetter = avatarEl.textContent.trim();
        }

        footer.innerHTML =
            '<div class="sidebar-user">' +
            '<div class="avatar avatar-sm">' + avatarLetter + '</div>' +
            '<span>' + avatarLetter + '</span>' +
            '</div>';

        if (logoutForm) {
            var logoutBtn = document.createElement('form');
            logoutBtn.action = logoutForm.action;
            logoutBtn.method = 'post';
            logoutBtn.style.display = 'inline';
            var csrfInput = logoutForm.querySelector('input[name="csrfmiddlewaretoken"]');
            if (csrfInput) {
                var hiddenInput = document.createElement('input');
                hiddenInput.type = 'hidden';
                hiddenInput.name = 'csrfmiddlewaretoken';
                hiddenInput.value = csrfInput.value;
                logoutBtn.appendChild(hiddenInput);
            }
            var logoutButton = document.createElement('button');
            logoutButton.type = 'submit';
            logoutButton.className = 'btn btn-outline-accent btn-sm font-sans font-500';
            logoutButton.textContent = 'Logout';
            logoutBtn.appendChild(logoutButton);
            footer.appendChild(logoutBtn);
        }

        sidebarNav.appendChild(footer);

        /* Append to root */
        var root = document.getElementById('root');
        root.appendChild(overlay);
        root.appendChild(sidebarNav);
    }

    function buildSidebarDropdown(dropdownEl) {
        var triggerLink = dropdownEl.querySelector('.nav-link');
        var contentEl = dropdownEl.querySelector('.dropdown-content');
        if (!triggerLink || !contentEl) return null;

        var wrapper = document.createElement('div');
        wrapper.className = 'sidebar-dropdown';

        /* Check if this dropdown (or its children) is active */
        if (triggerLink.classList.contains('active') ||
            contentEl.querySelector('.active')) {
            wrapper.classList.add('open');
        }

        var trigger = document.createElement('button');
        trigger.className = 'sidebar-dropdown-trigger';
        trigger.setAttribute('aria-expanded', wrapper.classList.contains('open') ? 'true' : 'false');
        trigger.innerHTML =
            triggerLink.textContent.trim() +
            '<svg class="dropdown-arrow" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
            '<polyline points="6 9 12 15 18 9"></polyline>' +
            '</svg>';

        trigger.addEventListener('click', function (e) {
            e.preventDefault();
            var isOpen = wrapper.classList.toggle('open');
            trigger.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });

        var content = document.createElement('div');
        content.className = 'sidebar-dropdown-content';

        var items = contentEl.querySelectorAll('.dropdown-item');
        for (var i = 0; i < items.length; i++) {
            var item = items[i];
            var subLink = document.createElement('a');
            subLink.className = 'sidebar-dropdown-item';
            subLink.href = item.href;
            subLink.textContent = item.textContent.trim();
            if (item.classList.contains('active')) {
                subLink.classList.add('active');
            }
            content.appendChild(subLink);
        }

        wrapper.appendChild(trigger);
        wrapper.appendChild(content);
        return wrapper;
    }

    function bindEvents() {
        /* Hamburger toggle */
        hamburgerBtn.addEventListener('click', function () {
            openSidebar();
        });

        /* Overlay click → close */
        overlay.addEventListener('click', function () {
            closeSidebar();
        });

        /* ESC key → close */
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && isSidebarOpen()) {
                closeSidebar();
            }
        });

        /* Nav links inside sidebar → close on click */
        sidebarNav.addEventListener('click', function (e) {
            var target = e.target;
            /* Only close for direct nav links, not dropdown triggers */
            if (target.classList.contains('sidebar-nav-link') ||
                target.classList.contains('sidebar-dropdown-item')) {
                closeSidebar();
            }
        });

        /* Resize listener — close sidebar when resizing above breakpoint */
        var resizeTimer;
        window.addEventListener('resize', function () {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(function () {
                if (window.innerWidth > BREAKPOINT && isSidebarOpen()) {
                    closeSidebar();
                }
            }, 150);
        });
    }

    function openSidebar() {
        document.body.setAttribute('data-sidebar-open', '');
        document.body.classList.add('sidebar-open');
        hamburgerBtn.setAttribute('aria-expanded', 'true');
    }

    function closeSidebar() {
        document.body.removeAttribute('data-sidebar-open');
        document.body.classList.remove('sidebar-open');
        hamburgerBtn.setAttribute('aria-expanded', 'false');
    }

    function isSidebarOpen() {
        return document.body.hasAttribute('data-sidebar-open');
    }

    /* Initialize on DOM ready */
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
