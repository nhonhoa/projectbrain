/*
Component UIDialog dùng chung — thay thế alert()/confirm() native bằng dialog HTML.

Lý do: dialog native chặn trình duyệt (không automation/AI test được), khó đọc, không
hiện được nhiều dòng. Component tự vẽ overlay riêng (không dùng Bootstrap Modal JS) nên
hiện được ĐÈ LÊN modal khác mà không lỗi backdrop. Nhúng MỘT lần trong base template
({% include "hub_ui/ui_dialog.html" %}) → mọi trang gọi trực tiếp, KHÔNG include lại.

API (đều trả Promise — dùng await trong hàm async):
  await UIDialog.alert(message, {title?, variant?, detail?})   // variant: info|success|warning|danger
  const ok = await UIDialog.confirm(message, {title?, okText?, cancelText?, variant?, detail?})
  UIDialog.toast(message, variant?)                            // thông báo nhỏ góc phải, tự ẩn 3s
action (tùy chọn, confirm/prompt): hàm gọi máy chủ khi bấm nút xác nhận, trả Promise. Dialog KHÔNG đóng
ngay: nút xác nhận hiện trạng thái chờ (HubBusy), nút hủy, Esc và Enter bị khóa tới khi xong. Xong thì đóng,
confirm trả true, prompt trả chuỗi đã nhập (action nhận chuỗi đó). Lỗi thì đóng và Promise bị reject với
lỗi đó (bắt bằng try/catch, vd HubApi.showError). UIDialog.actions === true: bản này hiểu action.
Message hiện dạng text (gán bằng textContent: không bao giờ chèn HTML, giữ xuống dòng 
).
detail (tùy chọn, alert/confirm/prompt): khối chi tiết dài hơn, chữ nhỏ, cuộn được, cũng là text thuần.
Selector ổn định cho automation: #ui-dialog, #ui-dialog-message, #ui-dialog-ok, #ui-dialog-cancel.
Không cần Bootstrap hay font `bi`: giao diện là các class .hub-dialog* / .hub-toast* trong hub-ui.css, icon là
SVG nhúng sẵn, phần ẩn dùng thuộc tính `hidden`. Bàn phím: Esc = hủy; Enter bấm nút đang focus (ô nhập: xác nhận).
confirm variant "danger" focus nút Hủy lúc mở (Enter lỡ tay không xóa dữ liệu); các variant khác focus nút OK.

Nạp SAU hub-ui.js (HubBusy, HubConfirm tự nhận UIDialog nếu có). Không cần Django:
  <script src="/hub-ui/static/hub-ui.js"></script>
  <script src="/hub-ui/static/ui-dialog.js"></script>
App Django: {% include "hub_ui/ui_dialog.html" %} chỉ còn nạp file này.
*/
window.UIDialog = (function () {
    // Icon SVG nhúng sẵn (chuỗi cố định của package, không chứa dữ liệu người dùng); màu theo class variant.
    const SVG = (body) => '<svg viewBox="0 0 16 16" width="1em" height="1em" fill="currentColor" aria-hidden="true" focusable="false">' + body + "</svg>";
    const VARIANT_ICON = {
        info: SVG('<path d="M8 16A8 8 0 1 0 8 0a8 8 0 0 0 0 16zm.93-9.41-1 4.7c-.07.34.04.5.3.5.19 0 .46-.07.62-.2l-.08.38c-.24.28-.77.5-1.23.5-.6 0-.87-.36-.7-1.12l.73-3.41c.06-.26 0-.34-.26-.4l-.4-.08.07-.35 2.95-.37zM8 4.5a.9.9 0 1 1 0 1.8.9.9 0 0 1 0-1.8z"/>'),
        success: SVG('<path d="M16 8A8 8 0 1 1 0 8a8 8 0 0 1 16 0zm-3.97-3.03a.75.75 0 0 0-1.08.02L7.48 9.4 5.3 7.22a.75.75 0 0 0-1.06 1.06l2.7 2.7a.75.75 0 0 0 1.07-.02l4.04-5.05a.75.75 0 0 0-.02-.96z"/>'),
        warning: SVG('<path d="M8.98 1.57a1.15 1.15 0 0 0-1.96 0L.17 13.43A1.15 1.15 0 0 0 1.15 15h13.7a1.15 1.15 0 0 0 .98-1.57L8.98 1.57zM8 5c.54 0 .95.46.9.99l-.35 3.5a.55.55 0 0 1-1.1 0l-.35-3.5A.9.9 0 0 1 8 5zm0 6.2a1 1 0 1 1 0 2 1 1 0 0 1 0-2z"/>'),
        danger: SVG('<path d="M4.54.15A.5.5 0 0 1 4.9 0h6.2a.5.5 0 0 1 .36.15l4.39 4.39a.5.5 0 0 1 .15.36v6.2a.5.5 0 0 1-.15.36l-4.39 4.39a.5.5 0 0 1-.36.15H4.9a.5.5 0 0 1-.36-.15L.15 11.46A.5.5 0 0 1 0 11.1V4.9a.5.5 0 0 1 .15-.36L4.54.15zM8 4a.9.9 0 0 0-.9.99l.35 3.5a.55.55 0 0 0 1.1 0l.35-3.5A.9.9 0 0 0 8 4zm0 6.2a1 1 0 1 0 0 2 1 1 0 0 0 0-2z"/>'),
    };
    let overlay = null;
    let pendingResolve = null;
    let pendingReject = null;
    let current = null;    // opts của dialog đang mở
    let working = false;   // action đang chạy: không đóng, không chạy lại

    function build() {
        if (overlay) return;
        overlay = document.createElement("div");
        overlay.id = "ui-dialog";
        overlay.setAttribute("role", "dialog");
        overlay.setAttribute("aria-modal", "true");
        overlay.style.cssText = "position:fixed; inset:0; z-index:4000; background:rgba(0,0,0,.45); display:none; align-items:center; justify-content:center;";
        overlay.className = "hub-dialog";
        overlay.innerHTML = `
            <div class="hub-dialog-box" style="width:min(520px, 92vw); background:var(--hub-surface, #fff); color:var(--hub-text, #212529);">
                <div class="hub-dialog-body">
                    <span id="ui-dialog-icon" class="hub-dialog-icon" aria-hidden="true"></span>
                    <div class="hub-dialog-main">
                        <h6 id="ui-dialog-title" class="hub-dialog-title"></h6>
                        <div id="ui-dialog-message" style="white-space:pre-wrap; word-break:break-word;" class="hub-dialog-message"></div>
                        <pre id="ui-dialog-detail" class="hub-dialog-detail" hidden></pre>
                        <input type="text" id="ui-dialog-input" class="hub-dialog-input" autocomplete="off" hidden>
                    </div>
                </div>
                <div class="hub-dialog-foot">
                    <button type="button" id="ui-dialog-cancel" class="hub-dialog-btn hub-dialog-btn--secondary"></button>
                    <button type="button" id="ui-dialog-ok" class="hub-dialog-btn hub-dialog-btn--primary"></button>
                </div>
            </div>`;
        document.body.appendChild(overlay);
        overlay.querySelector("#ui-dialog-ok").addEventListener("click", () => finish(true));
        overlay.querySelector("#ui-dialog-cancel").addEventListener("click", () => finish(false));
        // Bootstrap Modal đang mở có focus trap (bắt focusin ở document) kéo focus về modal → ô nhập của
        // dialog đè lên modal không gõ được. Chặn focusin nổi lên document để giữ focus trong dialog.
        overlay.addEventListener("focusin", (e) => e.stopPropagation());
        overlay.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                // Không để Esc lọt tới <dialog> chứa overlay (nó sẽ tự đóng cả popup phía sau).
                e.preventDefault();
                e.stopPropagation();
                finish(false);
            }
            else if (e.key === "Enter") {
                // Enter bấm nút đang focus (nút Hủy thì hủy). Luôn chặn mặc định, cả ở ô nhập: dialog kế tiếp mở
                // ngay trong lúc xử lý phím này và focus nút OK của nó; không chặn thì keypress Enter bấm luôn nút đó.
                e.preventDefault();
                finish(!(e.target && e.target.id === "ui-dialog-cancel"));
            }
        });
    }

    function close(result, error) {
        overlay.style.display = "none";
        const resolve = pendingResolve, reject = pendingReject;
        pendingResolve = pendingReject = current = null;
        if (error !== undefined) { if (reject) reject(error); } else if (resolve) resolve(result);
    }

    function finish(result) {
        if (!overlay || working || !pendingResolve) return;
        if (result && current && typeof current.action === "function") { run(current); return; }
        close(result);
    }

    function run(opts) {
        const ok = overlay.querySelector("#ui-dialog-ok");
        const cancel = overlay.querySelector("#ui-dialog-cancel");
        const field = overlay.querySelector("#ui-dialog-input");
        const value = opts.input ? (field.value || "").trim() : undefined;
        if (opts.input && opts.required !== false && !value) { field.focus(); return; }
        working = true;
        cancel.disabled = true;
        // Dialog khác mở đè trong lúc chờ thì kết quả chỉ trả cho dialog này, không đóng dialog kia.
        const resolve = pendingResolve, reject = pendingReject;
        const end = (result, error) => {
            working = false;
            cancel.disabled = false;
            if (pendingResolve === resolve) close(result, error);
            else if (error !== undefined) reject(error);
            else resolve(result);
        };
        const work = () => opts.action(value);
        let job;
        if (window.HubBusy) {
            job = window.HubBusy.during(ok, work);
        } else {   // trang không nạp hub-ui.js: chỉ khóa nút
            ok.disabled = true;
            ok.setAttribute("aria-busy", "true");
            job = Promise.resolve().then(work).finally(() => { ok.disabled = false; ok.removeAttribute("aria-busy"); });
        }
        job.then(
            () => end(opts.input ? value : true),
            (err) => end(undefined, err === undefined ? new Error("") : err),
        );
    }

    // <dialog> mở bằng showModal() nằm ở top layer và làm phần còn lại của trang inert: overlay gắn ở body sẽ
    // bị che và không bấm được. Có dialog modal đang mở thì gắn overlay (và toast) vào trong dialog đó.
    function host() {
        let modals = [];
        if (typeof document.querySelectorAll === "function") {
            try { modals = Array.from(document.querySelectorAll("dialog:modal")); }
            catch (e) { modals = Array.from(document.querySelectorAll("dialog[open]")); }
        }
        if (!modals.length) return document.body;
        const active = document.activeElement;
        return modals.find((m) => active && m.contains && m.contains(active)) || modals[modals.length - 1];
    }

    function attach(el) {
        const h = host();
        if (h && el.parentNode !== h) h.appendChild(el);
    }

    function show(message, opts) {
        build();
        const variant = opts.variant || "info";
        const icon = overlay.querySelector("#ui-dialog-icon");
        icon.className = `hub-dialog-icon hub-dialog-icon--${VARIANT_ICON[variant] ? variant : "info"}`;
        icon.innerHTML = VARIANT_ICON[variant] || VARIANT_ICON.info;
        overlay.querySelector("#ui-dialog-title").textContent = opts.title || "";
        overlay.querySelector("#ui-dialog-message").textContent = message == null ? "" : String(message);
        const detail = overlay.querySelector("#ui-dialog-detail");
        detail.textContent = opts.detail == null ? "" : String(opts.detail);
        detail.hidden = opts.detail == null || opts.detail === "";
        const ok = overlay.querySelector("#ui-dialog-ok");
        const cancel = overlay.querySelector("#ui-dialog-cancel");
        ok.textContent = opts.okText || "OK";
        ok.className = `hub-dialog-btn hub-dialog-btn--${variant === "danger" ? "danger" : "primary"}`;
        cancel.textContent = opts.cancelText || "Hủy";
        cancel.style.display = opts.showCancel ? "" : "none";
        const field = overlay.querySelector("#ui-dialog-input");
        field.hidden = !opts.input;
        if (opts.input) {
            field.placeholder = opts.input.placeholder || "";
            field.value = opts.input.value || "";
        }
        current = opts;
        attach(overlay);
        overlay.style.display = "flex";
        if (opts.input) setTimeout(() => field.focus(), 50);
        else if (variant === "danger" && opts.showCancel) cancel.focus();   // xóa/hủy dữ liệu: Enter lỡ tay = Hủy
        else ok.focus();
        return new Promise((resolve, reject) => { pendingResolve = resolve; pendingReject = reject; });
    }

    function alert(message, opts) {
        opts = opts || {};
        return show(message, {
            title: opts.title ?? "Thông báo", variant: opts.variant || "info", showCancel: false, detail: opts.detail,
        }).then(() => undefined);
    }

    function confirm(message, opts) {
        opts = opts || {};
        return show(message, {
            title: opts.title ?? "Xác nhận", variant: opts.variant || "warning", showCancel: true,
            okText: opts.okText || "Đồng ý", cancelText: opts.cancelText || "Hủy", detail: opts.detail,
            action: opts.action,
        });
    }

    function prompt(message, opts) {
        // Hỏi một dòng text (lý do hủy, ghi chú...) — thay window.prompt() native.
        // Trả chuỗi đã nhập, hoặc null nếu người dùng đóng dialog.
        opts = opts || {};
        return show(message, {
            title: opts.title ?? "Nhập thông tin",
            variant: opts.variant || "warning",
            showCancel: true,
            okText: opts.okText || "Xác nhận",
            cancelText: opts.cancelText || "Đóng",
            detail: opts.detail,
            input: { placeholder: opts.placeholder || "", value: opts.value || "" },
            action: opts.action, required: opts.required,
        }).then((ok) => {
            const value = (overlay.querySelector("#ui-dialog-input").value || "").trim();
            if (!ok) return null;
            // Bắt buộc nhập (mặc định) mà bỏ trống thì hỏi lại thay vì trả rỗng.
            if (opts.required !== false && !value) return prompt(message, opts);
            return value;
        });
    }

    function toast(message, variant) {
        let wrap = document.getElementById("ui-toast-wrap");
        if (!wrap) {
            wrap = document.createElement("div");
            wrap.id = "ui-toast-wrap";
            wrap.style.cssText = "position:fixed; right:16px; bottom:16px; z-index:4100; display:flex; flex-direction:column; gap:8px;";
        }
        attach(wrap);
        const el = document.createElement("div");
        el.className = `hub-toast hub-toast--${variant || "success"} ui-toast`;
        el.setAttribute("role", "status");
        el.textContent = message;
        wrap.appendChild(el);
        setTimeout(() => el.remove(), 3000);
    }

    return { alert, confirm, prompt, toast, actions: true };
})();
