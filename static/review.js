const icons = {
  back: "M19 12H5m6 6-6-6 6-6",
  print: "M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h1",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
  open: "M14 3h7v7M21 3 11 13M9 5H4v15h15v-5",
  check: "M4 12l5 5L20 6",
  flag: "M5 21V4c5-4 9 4 15 0v11c-6 4-10-4-15 0",
  doc: "M14 2H5v20h14V7l-5-5ZM14 2v6h5M9 12h6m-6 4h4",
  next: "m9 6 6 6-6 6",
  prev: "m15 6-6 6 6 6"
};
function svg(icon) {
  return `<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[icon]}"/></svg>`;
}

// PDF contents, filenames and reviewer notes are all untrusted.
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function cell(input) {
  const text = String(input ?? "");
  const safe = /^[\s\u0000-\u001f]*[=+@\-＝＋＠－]/u.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}
function exportCSV(items, names, warnings) {
  const rows = [["Category","Requirement","Status","Value","Evidence","File","Page",
    "Prior evidence","Prior file","Prior page","Reviewed","Flagged","Reviewer notes","Analysis warnings"]];
  items.forEach(({category,title,status,value,text,doc,page,previous,done,flag,note}, index) => {
    rows.push([category,title,status,value,text,names[doc],page,previous?.text,
      previous ? names[previous.doc] : "",previous?.page,done ? "Yes":"No",
      flag ? "Yes":"No",note,index === 0 ? warnings.join("\n") : ""]);
  });
  const csv = rows.map(row => row.map(cell).join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\uFEFF", csv], {type:"text/csv;charset=utf-8"}));
  a.download = "tender-review-" + new Date().toISOString().slice(0, 10) + ".csv";
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

export function renderReview(root, result, files, onClose) {
  // Start with changed requirements so reviewers can compare documents immediately.
  function priority(x) {
    if (x.status === "Changed") return 0;
    if (x.doc > 0) return 1;
    if (x.value && x.category === "Dates") return 2;
    if (x.value) return 3;
    return x.status === "Review" ? 4 : 5;
  }
  const items = [...result.items].sort((a,b) => priority(a) - priority(b))
    .map((item,i) => ({...item, i, done:false, flag:item.status === "Review", note:""}));
  const warnings = result.warnings || [];
  const names = files.map(file => file.name);
  const urls = files.map(file => URL.createObjectURL(file));
  const filters = {
    "All": () => true,
    "Amendments": x => x.doc > 0,
    "Key figures": x => !!x.value,
    "To review": x => !x.done,
    "Flagged": x => x.flag,
    "Reviewed": x => x.done,
  };
  let active = "All", selected = 0, visible = items, dirty = false;
  const $ = selector => root.querySelector(selector);
  const file = x => {
    const page = Number(x.page) || 1;
    const label = `${esc(names[x.doc])} · p. ${page}`;
    return urls[x.doc] ? `<a href="${urls[x.doc]}#page=${page}" target="_blank" rel="noopener noreferrer">${label} ${svg("open")}</a>` : label;
  };
  function evidence(x, label) {
    return `<section class="rv-evidence"><div><strong>${label}</strong>${file(x)}</div>
      <blockquote>${esc(x.text)}</blockquote></section>`;
  }
  function badge(x) {
    if (x.status === "Original") return "";
    return `<span class="rv-badge" data-status="${esc(x.status)}">${x.status === "Review" ? "Verify" : esc(x.status)}</span>`;
  }
  root.innerHTML = `<div class="rv">
    <div class="rv-top">
      <div><button class="rv-back" data-action="close">${svg("back")} New analysis</button>
        <h1 tabindex="-1">Tender review</h1>
        <p class="rv-filename">${svg("doc")} <span>${esc(names[0])}</span>
          ${names.length > 1 ? ` + ${names.length-1} amendment${names.length>2?"s":""}` : ""}</p>
      </div>
      ${items.length ? `<div class="rv-actions"><button data-action="print">${svg("print")} Print</button>
        <button data-action="export" class="rv-primary">${svg("download")} Export CSV</button></div>` : ""}
    </div>
    ${warnings.length ? `<details class="rv-warning" open><summary>${warnings.length} analysis warning${warnings.length>1?"s":""}</summary><ul>${warnings.map(w=>`<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}
    ${items.length ? `<div class="rv-work">
      <div class="rv-toolbar"><div class="rv-tabs" role="group" aria-label="Filter requirements"></div>
      <div class="rv-controls">
        <label>${svg("search")}<input aria-label="Search findings" type="search" placeholder="Search findings"></label>
        <select aria-label="Filter by category"><option value="">All categories</option>
          ${[...new Set(items.map(x=>x.category))].sort().map(c=>`<option>${esc(c)}</option>`).join("")}
        </select>
      </div></div>
      <div class="rv-layout">
        <div class="rv-aside"><div class="rv-count" aria-live="polite"></div>
        <div class="rv-list" role="group" aria-label="Findings"></div></div>
        <article class="rv-detail" aria-label="Selected requirement"></article>
      </div></div>
      <p class="rv-foot">Check every finding against the original documents. Notes stay in this tab. Export or print to keep all findings, including filtered rows.</p>
      <div class="rv-print"></div>` : '<p class="rv-empty">No requirements detected. Review the documents manually or try a different text-based PDF.</p>'}
    </div>`;

  function detail() {
    const x = items[selected];
    const index = visible.indexOf(x);
    $(".rv-detail").innerHTML = x ? `
      <div class="rv-line"><span>${esc(x.category)} ${badge(x)}</span>
        <div class="rv-nav"><small>${index+1} / ${visible.length}</small>
        <button aria-label="Previous finding" data-action="prev" ${index===0?"disabled":""}>${svg("prev")}</button>
        <button aria-label="Next finding" data-action="next" ${index===visible.length-1?"disabled":""}>${svg("next")}</button></div></div>
      <h2 tabindex="-1">${esc(x.title)}</h2>
      ${x.value && x.value !== x.title && x.value !== x.text ? `<p class="rv-value">${esc(x.value)}</p>`:""}
      ${x.previous ? evidence(x.previous, "Previous wording"):""}
      ${evidence(x, x.previous ? "Revised wording" : "Source text")}
      <label class="rv-notes">Reviewer notes
        <textarea rows="2" maxlength="10000" placeholder="Add a clarification, next step or owner…"></textarea>
      </label>
      <div class="rv-actions"><button aria-pressed="${x.flag}" data-action="flag">${svg("flag")} ${x.flag?"Flagged":"Flag"}</button>
        <button aria-pressed="${x.done}" data-action="done" class="rv-primary">${svg("check")} ${x.done?"Reviewed":"Mark reviewed"}</button>
      </div>` : '<p class="rv-empty">No matching findings. Try a different filter.</p>';
    if (x) $(".rv-notes textarea").value = x.note;
  }
  function update({reveal=false, reset=false} = {}) {
    if (!items.length) return;
    const query = $(".rv-controls input").value.trim().toLowerCase();
    const category = $(".rv-controls select").value;
    const matches = items.filter(x =>
      (!category || category === x.category) &&
      (!query || [x.title,x.text,x.value,x.previous?.text,x.note,names[x.doc]].join(" ").toLowerCase().includes(query)));
    const oldIndex = visible.indexOf(items[selected]);
    visible = matches.filter(filters[active]);
    if (reset || !visible.includes(items[selected])) {
      selected = visible[reset ? 0 : Math.max(0,Math.min(oldIndex,visible.length-1))]?.i ?? -1;
    }
    $(".rv-tabs").innerHTML = Object.entries(filters).map(([key,test]) =>
      `<button data-tab="${key}" aria-pressed="${key===active}">${key} <span>${matches.filter(test).length}</span></button>`
    ).join("");
    $(".rv-count").textContent = `${visible.length} of ${items.length} findings · ${items.filter(x=>x.done).length} reviewed`;
    $(".rv-list").innerHTML = visible.map(x => `
      <button data-index="${x.i}" aria-current="${x.i === selected}">
        <span class="rv-meta">${esc(x.category)} · p. ${Number(x.page)} ${badge(x)}
          ${x.flag ? '<i aria-label="Flagged">'+svg("flag")+'</i>' : ""}
          ${x.done ? '<b aria-label="Reviewed">'+svg("check")+'</b>' : ""}
        </span>
        <strong>${esc(x.title)}</strong><span class="rv-snippet">${esc(x.value || x.text)}</span>
      </button>`).join("");
    detail();
    const list = $(".rv-list");
    const current = list.querySelector('[aria-current="true"]');
    if (reset) list.scrollTop = 0;
    if (current && reveal) {
      const offset = current.offsetTop;
      if (offset < list.scrollTop || offset+current.offsetHeight > list.scrollTop+list.clientHeight)
        list.scrollTop = offset;
    }
  }
  function printRows() {
    if (!items.length) return;
    $(".rv-print").innerHTML = items.map(x => `<section>
      <h2>${esc(x.title)} · ${esc(x.status)}</h2>
      <p>${esc(x.category)} · ${x.done?"Reviewed":"Pending"}${x.flag?" · Flagged":""}</p>
      ${x.previous ? evidence(x.previous, "Previous wording"):""}
      ${evidence(x, "Source text")}
      ${x.note ? `<p>Notes · ${esc(x.note)}</p>` : ""}
      </section>`).join("");
  }
  function beforeUnload(e) {
    if (dirty) { e.preventDefault(); e.returnValue = true; }
  }
  const controller = new AbortController();
  const options = {signal:controller.signal};
  function cleanup() {
    controller.abort();
    urls.forEach(url => URL.revokeObjectURL(url));
  }
  window.addEventListener("beforeunload", beforeUnload, options);
  window.addEventListener("beforeprint", printRows, options);
  window.addEventListener("afterprint", () => $(".rv-print")?.replaceChildren(), options);
  root.addEventListener("input", e => {
    if (e.target.matches(".rv-notes textarea")) {
      items[selected].note = e.target.value;
      dirty = true;
    } else if (e.target.matches(".rv-controls input, .rv-controls select")) update({reset:true});
  }, options);
  root.addEventListener("click", e => {
    const button = e.target.closest(".rv button");
    if (!button) return;
    const {action,tab,index} = button.dataset;
    if (action === "close") {
      if (dirty && !confirm("Leave this review? Notes and review marks will be cleared. Export a copy first if needed.")) return;
      cleanup();
      onClose();
      return;
    }
    if (action === "export") return exportCSV(items, names, warnings);
    if (action === "print") return window.print();
    if (tab) {
      active = tab;
      update({reset:true});
      $('.rv-tabs [aria-pressed="true"]').focus({preventScroll:true});
      return;
    }
    const x = items[selected];
    if (index !== undefined) selected = Number(index);
    else if (action === "next" || action === "prev")
      selected = visible[visible.indexOf(x)+(action === "next" ? 1 : -1)].i;
    else if (action === "flag" || action === "done") {
      x[action] = !x[action];
      dirty = true;
    } else return;
    update({reveal:true});
    const same = x === items[selected];
    const focus = (same && action && $(`[data-action="${action}"]`)) || $(".rv-detail h2") || $('.rv-tabs [aria-pressed="true"]');
    focus.focus({preventScroll:true});
    const panel = $(".rv-detail");
    if (!same && (panel.getBoundingClientRect().top < 72 || matchMedia("(max-width: 740px)").matches))
      panel.scrollIntoView({block:"start"});
  }, options);
  update();
  $(".rv h1").focus({preventScroll:true});
  return cleanup;
}
