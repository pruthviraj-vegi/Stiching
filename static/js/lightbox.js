/**
 * Image Lightbox — auto-initializes on any element with
 *   data-lightbox-src="<full-size-url>"
 *
 * Grouping: elements that share the same data-lightbox-group="<name>"
 *           become a scrollable gallery. Without a group, each image
 *           opens standalone.
 *
 * Caption: provide data-lightbox-caption="Sample Image" for a label.
 *
 * Usage in templates:
 *   <img src="{{ thumb_url }}"
 *        data-lightbox-src="{{ full_url }}"
 *        data-lightbox-group="item-{{ item.pk }}"
 *        data-lightbox-caption="Cloth Image"
 *        style="cursor:pointer">
 */
(function () {
    'use strict';

    // ── Build DOM ──
    const overlay = document.createElement('div');
    overlay.className = 'lightbox-overlay';
    overlay.innerHTML = `
        <button class="lightbox-close" aria-label="Close" title="Close">&times;</button>
        <div class="lightbox-counter"></div>
        <button class="lightbox-prev" aria-label="Previous image" title="Previous">&#8249;</button>
        <button class="lightbox-next" aria-label="Next image" title="Next">&#8250;</button>
        <div class="lightbox-spinner hidden"></div>
        <div class="lightbox-img-wrap"><img alt=""></div>
        <div class="lightbox-caption"></div>
    `;
    document.body.appendChild(overlay);

    const closeBtn  = overlay.querySelector('.lightbox-close');
    const prevBtn   = overlay.querySelector('.lightbox-prev');
    const nextBtn   = overlay.querySelector('.lightbox-next');
    const counter   = overlay.querySelector('.lightbox-counter');
    const caption   = overlay.querySelector('.lightbox-caption');
    const imgWrap   = overlay.querySelector('.lightbox-img-wrap');
    const img       = imgWrap.querySelector('img');
    const spinner   = overlay.querySelector('.lightbox-spinner');

    let currentGroup = [];
    let currentIndex = 0;

    // ── Helpers ──
    function show(index) {
        if (index < 0 || index >= currentGroup.length) return;
        currentIndex = index;
        const item = currentGroup[currentIndex];

        // Show spinner, hide image until loaded
        spinner.classList.remove('hidden');
        img.classList.remove('loaded');

        img.onload = function () {
            spinner.classList.add('hidden');
            img.classList.add('loaded');
        };
        img.onerror = function () {
            spinner.classList.add('hidden');
            img.classList.add('loaded');
        };
        img.src = item.src;
        img.alt = item.caption || '';

        // Counter
        counter.textContent = `${currentIndex + 1} / ${currentGroup.length}`;
        overlay.setAttribute('data-count', currentGroup.length);

        // Caption
        if (item.caption) {
            caption.textContent = item.caption;
            caption.style.display = '';
        } else {
            caption.style.display = 'none';
        }
    }

    function open(groupItems, startIndex) {
        currentGroup = groupItems;
        show(startIndex);
        overlay.classList.add('active');
        document.body.style.overflow = 'hidden';
    }

    function close() {
        overlay.classList.remove('active');
        document.body.style.overflow = '';
        // Reset after transition
        setTimeout(() => {
            img.src = '';
            img.classList.remove('loaded');
        }, 300);
    }

    function prev() {
        if (currentGroup.length <= 1) return;
        show(currentIndex <= 0 ? currentGroup.length - 1 : currentIndex - 1);
    }

    function next() {
        if (currentGroup.length <= 1) return;
        show(currentIndex >= currentGroup.length - 1 ? 0 : currentIndex + 1);
    }

    // ── Event listeners ──
    closeBtn.addEventListener('click', close);
    prevBtn.addEventListener('click', prev);
    nextBtn.addEventListener('click', next);

    // Click backdrop to close
    overlay.addEventListener('click', function (e) {
        if (e.target === overlay || e.target === imgWrap) close();
    });

    // Keyboard
    document.addEventListener('keydown', function (e) {
        if (!overlay.classList.contains('active')) return;
        if (e.key === 'Escape') close();
        if (e.key === 'ArrowLeft')  prev();
        if (e.key === 'ArrowRight') next();
    });

    // Touch swipe
    let touchStartX = 0;
    let touchStartY = 0;
    overlay.addEventListener('touchstart', function (e) {
        touchStartX = e.changedTouches[0].screenX;
        touchStartY = e.changedTouches[0].screenY;
    }, { passive: true });
    overlay.addEventListener('touchend', function (e) {
        const dx = e.changedTouches[0].screenX - touchStartX;
        const dy = e.changedTouches[0].screenY - touchStartY;
        // Only trigger if horizontal swipe is dominant and > 50px
        if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > 50) {
            if (dx < 0) next();
            else prev();
        }
    }, { passive: true });

    // ── Auto-bind triggers ──
    // Uses event delegation on document body for dynamically added content.
    document.addEventListener('click', function (e) {
        const trigger = e.target.closest('[data-lightbox-src]');
        if (!trigger) return;
        e.preventDefault();
        e.stopPropagation();

        const groupName = trigger.getAttribute('data-lightbox-group') || null;
        let groupItems = [];
        let startIndex = 0;

        if (groupName) {
            const elements = document.querySelectorAll(`[data-lightbox-group="${groupName}"]`);
            elements.forEach(function (el, i) {
                groupItems.push({
                    src: el.getAttribute('data-lightbox-src'),
                    caption: el.getAttribute('data-lightbox-caption') || '',
                });
                if (el === trigger) startIndex = i;
            });
        } else {
            groupItems.push({
                src: trigger.getAttribute('data-lightbox-src'),
                caption: trigger.getAttribute('data-lightbox-caption') || '',
            });
        }

        open(groupItems, startIndex);
    });
})();
