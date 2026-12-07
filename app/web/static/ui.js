/* Giao diện sáng/tối + hàm dịch dùng chung cho JavaScript. */
(function () {
  'use strict';

  var KEY = 'fbx-theme';
  var root = document.documentElement;

  function current() {
    return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }

  function store(mode) {
    try {
      localStorage.setItem(KEY, mode);
    } catch (err) {
      /* chế độ riêng tư có thể chặn localStorage — cookie là đường dự phòng */
    }
    document.cookie = 'theme=' + mode + ';path=/;max-age=31536000;samesite=lax';
  }

  function apply(mode) {
    if (mode === 'dark') {
      root.setAttribute('data-theme', 'dark');
    } else {
      root.setAttribute('data-theme', 'light');
    }
    var link = document.getElementById('themeToggle');
    if (link) {
      // Không có JS thì href này là đường dự phòng; có JS thì ta đổi tại chỗ.
      link.setAttribute('href', '/theme/' + (mode === 'dark' ? 'light' : 'dark'));
      if (link.dataset.titleLight && link.dataset.titleDark) {
        link.title = mode === 'dark' ? link.dataset.titleLight : link.dataset.titleDark;
      }
      link.setAttribute('aria-pressed', mode === 'dark' ? 'true' : 'false');
    }
  }

  function toggle() {
    var next = current() === 'dark' ? 'light' : 'dark';
    apply(next);
    store(next);
  }

  var toggleEl = document.getElementById('themeToggle');
  if (toggleEl) {
    toggleEl.addEventListener('click', function (event) {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      toggle();
    });
  }

  // Theo dõi thay đổi giao diện của hệ điều hành khi người dùng chưa tự chọn.
  if (window.matchMedia) {
    var media = window.matchMedia('(prefers-color-scheme: dark)');
    var onChange = function (event) {
      var saved = null;
      try {
        saved = localStorage.getItem(KEY);
      } catch (err) {
        saved = null;
      }
      if (!saved) apply(event.matches ? 'dark' : 'light');
    };
    if (media.addEventListener) media.addEventListener('change', onChange);
  }

  /* --------------------------------------------------------------- dịch chuỗi */
  var bundle = window.__I18N__ || { lang: 'vi', messages: {} };

  window.fbxT = function (key, params) {
    var template = bundle.messages[key];
    if (template === undefined) return key;
    if (!params) return template;
    return template.replace(/\{(\w+)\}/g, function (match, name) {
      return Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : match;
    });
  };

  window.fbxLang = bundle.lang || 'vi';
})();
