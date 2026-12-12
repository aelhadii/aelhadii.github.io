(function () {
  "use strict";

  var root = document.body.dataset.root || "";
  var page = document.body.dataset.page || "";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------------------
     Theme
     --------------------------------------------------------------------- */

  var themeMeta = document.getElementById("theme-color");
  var themeToggles = document.querySelectorAll("[data-theme-toggle]");

  function syncTheme(theme) {
    if (themeMeta) {
      themeMeta.setAttribute("content", theme === "light" ? "#faf9f5" : "#171614");
    }
    themeToggles.forEach(function (button) {
      button.setAttribute(
        "aria-label",
        theme === "dark" ? "Switch to light theme" : "Switch to dark theme"
      );
      button.setAttribute("aria-pressed", theme === "light" ? "false" : "true");
    });
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch (error) {
      /* storage may be unavailable */
    }
    syncTheme(theme);
  }

  syncTheme(document.documentElement.dataset.theme || "dark");

  themeToggles.forEach(function (button) {
    button.addEventListener("click", function (event) {
      var next =
        document.documentElement.dataset.theme === "light" ? "dark" : "light";

      if (document.startViewTransition && !reduceMotion) {
        var x = event.clientX || window.innerWidth - 40;
        var y = event.clientY || 40;
        var radius = Math.hypot(
          Math.max(x, window.innerWidth - x),
          Math.max(y, window.innerHeight - y)
        );
        var transition = document.startViewTransition(function () {
          applyTheme(next);
        });
        transition.ready.then(function () {
          document.documentElement.animate(
            {
              clipPath: [
                "circle(0px at " + x + "px " + y + "px)",
                "circle(" + radius + "px at " + x + "px " + y + "px)",
              ],
            },
            {
              duration: 460,
              easing: "cubic-bezier(0.4, 0, 0.2, 1)",
              pseudoElement: "::view-transition-new(root)",
            }
          );
        });
      } else {
        applyTheme(next);
      }
    });
  });

  /* ---------------------------------------------------------------------
     Header, mobile menu, scroll progress, TOC
     --------------------------------------------------------------------- */

  var header = document.querySelector("[data-header]");
  var progress = document.querySelector("[data-progress]");
  var tocLinks = Array.prototype.slice.call(
    document.querySelectorAll(".toc-list a")
  );
  var headings = tocLinks
    .map(function (link) {
      return document.getElementById(link.getAttribute("href").slice(1));
    })
    .filter(Boolean);
  var menuToggle = document.querySelector("[data-menu-toggle]");
  var siteNav = document.getElementById("site-nav");

  function setMenu(open) {
    document.body.classList.toggle("menu-open", open);
    if (menuToggle) {
      menuToggle.setAttribute("aria-expanded", String(open));
      menuToggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    }
  }

  if (menuToggle) {
    menuToggle.addEventListener("click", function () {
      setMenu(!document.body.classList.contains("menu-open"));
    });
  }
  if (siteNav) {
    siteNav.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        setMenu(false);
      });
    });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("menu-open")) {
      setMenu(false);
    }
  });
  document.addEventListener("click", function (event) {
    if (
      document.body.classList.contains("menu-open") &&
      header &&
      !header.contains(event.target)
    ) {
      setMenu(false);
    }
  });

  function syncScroll() {
    if (header) {
      header.classList.toggle("is-scrolled", window.scrollY > 8);
    }

    if (progress) {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      var ratio = max > 0 ? window.scrollY / max : 0;
      progress.style.transform = "scaleX(" + Math.max(0, Math.min(1, ratio)) + ")";
    }

    if (headings.length) {
      var current = headings[0];
      headings.forEach(function (heading) {
        if (heading.getBoundingClientRect().top <= 150) {
          current = heading;
        }
      });
      tocLinks.forEach(function (link) {
        var active = link.getAttribute("href") === "#" + current.id;
        link.classList.toggle("is-active", active);
        if (active) {
          link.setAttribute("aria-current", "location");
        } else {
          link.removeAttribute("aria-current");
        }
      });
    }
  }

  var scrollQueued = false;
  window.addEventListener(
    "scroll",
    function () {
      if (!scrollQueued) {
        scrollQueued = true;
        window.requestAnimationFrame(function () {
          syncScroll();
          scrollQueued = false;
        });
      }
    },
    { passive: true }
  );
  window.addEventListener("resize", syncScroll, { passive: true });
  syncScroll();

  /* ---------------------------------------------------------------------
     Heading permalinks
     --------------------------------------------------------------------- */

  if (page === "post") {
    document
      .querySelectorAll(".post-body h2[id], .post-body h3[id]")
      .forEach(function (heading) {
        var anchor = document.createElement("a");
        anchor.className = "heading-anchor";
        anchor.href = "#" + heading.id;
        anchor.textContent = "#";
        anchor.setAttribute("aria-label", "Link to this section");
        heading.appendChild(anchor);
      });
  }

  /* ---------------------------------------------------------------------
     Reveal on scroll
     --------------------------------------------------------------------- */

  var revealItems = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window) || reduceMotion) {
    revealItems.forEach(function (item) {
      item.classList.add("is-visible");
    });
  } else {
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.05 }
    );
    revealItems.forEach(function (item) {
      observer.observe(item);
    });
  }

  /* ---------------------------------------------------------------------
     Copy helpers
     --------------------------------------------------------------------- */

  function legacyCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
    } catch (error) {
      /* noop */
    }
    document.body.removeChild(area);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () {
        legacyCopy(text);
      });
    }
    legacyCopy(text);
    return Promise.resolve();
  }

  document.querySelectorAll(".code-copy").forEach(function (button) {
    button.addEventListener("click", function () {
      var block = button.closest(".code-block");
      var code = block ? block.querySelector("code") : null;
      if (!code) return;
      copyText(code.innerText).then(function () {
        var label = button.querySelector("span");
        var original = label ? label.textContent : "";
        button.classList.add("is-copied");
        if (label) label.textContent = "Copied";
        window.setTimeout(function () {
          button.classList.remove("is-copied");
          if (label) label.textContent = original;
        }, 1600);
      });
    });
  });

  document.querySelectorAll("[data-copy-link]").forEach(function (button) {
    button.addEventListener("click", function () {
      var url = button.getAttribute("data-url") || window.location.href;
      var original = button.textContent;
      copyText(url).then(function () {
        button.textContent = "Copied";
        window.setTimeout(function () {
          button.textContent = original;
        }, 1600);
      });
    });
  });

  /* ---------------------------------------------------------------------
     Writing filters
     --------------------------------------------------------------------- */

  var filterRow = document.querySelector("[data-filter-row]");
  if (filterRow) {
    var chips = filterRow.querySelectorAll("[data-filter]");
    var rows = Array.prototype.slice.call(
      document.querySelectorAll("[data-archive] .archive-row")
    );
    var countLabel = document.querySelector("[data-filter-count]");
    var empty = document.querySelector("[data-empty-state]");

    function applyFilter(tag) {
      var visible = 0;
      rows.forEach(function (row) {
        var tags = (row.dataset.tags || "").split(" ");
        var show = tag === "all" || tags.indexOf(tag) !== -1;
        row.hidden = !show;
        if (show) visible += 1;
      });
      if (countLabel) {
        countLabel.textContent =
          visible + (visible === 1 ? " entry" : " entries");
      }
      if (empty) empty.hidden = visible !== 0;
      chips.forEach(function (chip) {
        chip.classList.toggle("is-active", chip.dataset.filter === tag);
      });
    }

    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        applyFilter(chip.dataset.filter);
      });
    });
  }

  /* ---------------------------------------------------------------------
     Search: dialog + index
     --------------------------------------------------------------------- */

  var dialog = document.getElementById("search-dialog");
  var dialogInput = document.getElementById("search-input");
  var resultsEl = dialog ? dialog.querySelector("[data-search-results]") : null;
  var searchIndex = null;
  var indexPromise = null;
  var activeResult = -1;
  var currentResults = [];

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function highlight(text, query) {
    var safe = escapeHtml(text);
    var tokens = query
      .trim()
      .split(/\s+/)
      .filter(function (token) {
        return token.length > 1;
      })
      .slice(0, 4);
    tokens.forEach(function (token) {
      var pattern = token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      try {
        safe = safe.replace(
          new RegExp("(" + pattern + ")", "ig"),
          "<mark>$1</mark>"
        );
      } catch (error) {
        /* noop */
      }
    });
    return safe;
  }

  function loadIndex() {
    if (searchIndex) return Promise.resolve(searchIndex);
    if (indexPromise) return indexPromise;
    indexPromise = fetch(root + "assets/search.json", { cache: "force-cache" })
      .then(function (response) {
        if (!response.ok) throw new Error("search index unavailable");
        return response.json();
      })
      .then(function (data) {
        searchIndex = Array.isArray(data) ? data : [];
        return searchIndex;
      })
      .catch(function () {
        searchIndex = [];
        return searchIndex;
      });
    return indexPromise;
  }

  function findResults(query) {
    if (!searchIndex) return [];
    var tokens = query
      .toLowerCase()
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    var pool = searchIndex;
    if (!tokens.length) {
      return pool.slice(0, 5).map(function (item) {
        return { item: item, score: 0 };
      });
    }
    var scored = [];
    pool.forEach(function (item) {
      var title = item.title.toLowerCase();
      var description = item.description.toLowerCase();
      var tags = item.tags.join(" ").toLowerCase();
      var body = item.body.toLowerCase();
      var haystack = title + " " + description + " " + tags + " " + body;
      var score = 0;
      for (var i = 0; i < tokens.length; i += 1) {
        if (haystack.indexOf(tokens[i]) === -1) return;
        if (title.indexOf(tokens[i]) !== -1) score += 10;
        if (tags.indexOf(tokens[i]) !== -1) score += 4;
        if (description.indexOf(tokens[i]) !== -1) score += 3;
      }
      scored.push({ item: item, score: score });
    });
    return scored
      .sort(function (a, b) {
        return b.score - a.score || (a.item.date < b.item.date ? 1 : -1);
      })
      .slice(0, 8);
  }

  function renderResults(query) {
    if (!resultsEl) return;
    currentResults = findResults(query);
    activeResult = -1;

    if (!currentResults.length) {
      resultsEl.innerHTML =
        '<p class="search-hint">No notes match “' +
        escapeHtml(query) +
        "”. Try a broader word.</p>";
      return;
    }

    resultsEl.innerHTML = currentResults
      .map(function (entry, index) {
        var item = entry.item;
        var meta = [item.date].concat(item.tags.slice(0, 2)).join(" · ");
        return (
          '<a class="search-result" href="' +
          escapeHtml(root + item.url) +
          '" data-result-index="' +
          index +
          '">' +
          '<span class="search-result-title">' +
          highlight(item.title, query) +
          "</span>" +
          '<span class="search-result-meta">' +
          escapeHtml(meta) +
          "</span>" +
          "</a>"
        );
      })
      .join("");
  }

  function setActiveResult(index) {
    if (!resultsEl) return;
    var links = resultsEl.querySelectorAll(".search-result");
    if (!links.length) return;
    activeResult = (index + links.length) % links.length;
    links.forEach(function (link, i) {
      link.classList.toggle("is-selected", i === activeResult);
    });
    links[activeResult].scrollIntoView({ block: "nearest" });
  }

  function openSearch(initialQuery) {
    if (!dialog) return;
    setMenu(false);
    if (!dialog.open) {
      dialog.showModal();
      document.body.classList.add("search-open");
    }
    loadIndex().then(function () {
      if (initialQuery != null) {
        dialogInput.value = initialQuery;
      }
      renderResults(dialogInput.value);
    });
    window.setTimeout(function () {
      dialogInput.focus();
      if (!dialogInput.value) dialogInput.select();
    }, 40);
  }

  document.querySelectorAll("[data-search-open]").forEach(function (trigger) {
    trigger.addEventListener("click", function (event) {
      event.preventDefault();
      openSearch("");
    });
  });

  if (dialog) {
    dialog.addEventListener("close", function () {
      document.body.classList.remove("search-open");
    });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });
    dialogInput.addEventListener("input", function () {
      renderResults(dialogInput.value);
    });
    dialog.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        dialog.close();
      }
    });
    dialogInput.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveResult(activeResult + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveResult(activeResult - 1);
      } else if (event.key === "Enter") {
        var links = resultsEl.querySelectorAll(".search-result");
        var target =
          activeResult >= 0 ? links[activeResult] : links[0];
        if (target) {
          event.preventDefault();
          window.location.href = target.getAttribute("href");
        }
      }
    });
    resultsEl.addEventListener("mousemove", function (event) {
      var link = event.target.closest(".search-result");
      if (!link) return;
      setActiveResult(Number(link.dataset.resultIndex));
    });
  }

  document.addEventListener("keydown", function (event) {
    var typing =
      event.target.tagName === "INPUT" ||
      event.target.tagName === "TEXTAREA" ||
      event.target.isContentEditable;
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openSearch("");
    } else if (event.key === "/" && !typing) {
      event.preventDefault();
      openSearch("");
    }
  });

  /* ---------------------------------------------------------------------
     Search page filter
     --------------------------------------------------------------------- */

  var pageSearchInput = document.getElementById("search-page-input");
  if (pageSearchInput) {
    var pageRows = Array.prototype.slice.call(
      document.querySelectorAll("[data-search-post]")
    );
    var emptyState = document.querySelector("[data-search-empty]");

    function filterPage(query) {
      var tokens = query
        .toLowerCase()
        .trim()
        .split(/\s+/)
        .filter(Boolean);
      var visible = 0;
      pageRows.forEach(function (row) {
        var haystack = (
          (row.dataset.title || "") +
          " " +
          (row.dataset.body || "")
        ).toLowerCase();
        var show = tokens.every(function (token) {
          return haystack.indexOf(token) !== -1;
        });
        row.hidden = !show;
        if (show) visible += 1;
      });
      if (emptyState) emptyState.hidden = visible !== 0;
    }

    var initialQuery = new URLSearchParams(window.location.search).get("q");
    if (initialQuery) {
      pageSearchInput.value = initialQuery;
      filterPage(initialQuery);
    }
    pageSearchInput.addEventListener("input", function () {
      filterPage(pageSearchInput.value);
      var url = new URL(window.location.href);
      if (pageSearchInput.value) {
        url.searchParams.set("q", pageSearchInput.value);
      } else {
        url.searchParams.delete("q");
      }
      window.history.replaceState({}, "", url);
    });
  }
})();
