/* Pre-raid Beast Mastery Hunter BiS, ranked from this site's item data. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function qClass(q) { return "q-" + (q || "common"); }
  function itemLink(it) {
    if (!it) return "—";
    return '<a href="#item-' + it.id + '" data-item-id="' + it.id + '" class="item-name ' + qClass(it.quality) + '">' +
      esc(it.name) + "</a>";
  }
  function sourceChip(it) {
    if (!it) return "";
    var kind = it.sourceKind || "";
    var label = { dungeon: "Dungeon", quest: "Quest", crafted: "Crafted", rep: "Reputation", vendor: "Vendor" }[kind] || kind;
    var title = it.source || "";
    var html = '<span class="bis-chip" title="' + esc(title) + '">' + esc(label || "Source") + "</span>";
    if (it.classicSourced) {
      html += '<span class="bis-chip bis-classic" title="From Classic data, may differ in Forever. Site stats are used when they disagree.">Classic data</span>';
    } else if (it.foreverDerived) {
      html += '<span class="bis-chip bis-forever" title="No Classic amount in the site cache; stats are calculated from Forever game data.">Forever stats</span>';
    }
    if (it.forever && !it.foreverDerived && !it.classicSourced) {
      html += '<span class="bis-chip bis-forever" title="Present in the Forever client item data.">Forever</span>';
    }
    return html;
  }
  function pickRow(label, it, extraClass) {
    if (!it) return "";
    return '<div class="bis-pick' + (extraClass ? " " + extraClass : "") + '">' +
      '<span class="bis-pick-label">' + esc(label) + "</span>" +
      '<span class="bis-pick-item">' + itemLink(it) + "</span>" +
      '<span class="bis-pick-src">' + sourceChip(it) +
      (it.source ? '<span class="bis-src-text" title="' + esc(it.source) + '">' + esc(it.source) + "</span>" : "") +
      "</span></div>";
  }

  function render() {
    var root = document.getElementById("preraidBisRoot");
    if (!root) return;
    var data = window.WOW_PRERAID_BIS;
    if (!data) {
      root.innerHTML = '<p class="muted">Pre-raid BiS data is missing.</p>';
      return;
    }
    var html = "";
    html += '<div class="bis-status">';
    html += '<span class="bis-chip">Beast Mastery Hunter · level 60 pre-raid</span>';
    html += '<span class="bis-chip">Ranked from this site’s item data</span>';
    html += "</div>";
    html += '<details class="bis-howto"><summary>How this list was ranked</summary>';
    html += "<p>" + esc(data.method) + "</p>";
    html += "<p>" + esc(data.trust) + "</p>";
    html += "<ul>";
    (data.excluded || []).forEach(function (s) { html += "<li>" + esc(s) + "</li>"; });
    (data.omissions || []).forEach(function (s) { html += "<li>" + esc(s) + "</li>"; });
    html += "</ul></details>";

    html += '<div class="bis-slots">';
    (data.slots || []).forEach(function (slot) {
      html += '<section class="bis-slot" data-slot="' + esc(slot.id) + '">';
      html += "<h3>" + esc(slot.label) + "</h3>";
      html += '<div class="bis-picks">';
      if (slot.count === 2) {
        html += pickRow("Best", slot.best, "is-best");
        html += pickRow("2nd", slot.second, "is-second");
      } else {
        html += pickRow("Best", slot.best, "is-best");
      }
      (slot.alternates || []).forEach(function (alt, i) {
        html += pickRow("Alt " + (i + 1), alt, "is-alt");
      });
      if (!slot.best) html += '<p class="muted">No pre-raid pick in the site data for this slot.</p>';
      html += "</div></section>";
    });
    html += "</div>";
    root.innerHTML = html;
  }

  window.PreraidBis = { render: render };
})();
