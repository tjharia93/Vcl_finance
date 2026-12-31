/* Native Desk page: shared review, ERP draft creation and QBO staging; no duplicate ledger logic. */
(() => {
    "use strict";
    const ROUTE = "petty-cash-accounting-review";
    const REVIEW = "vcl_finance.petty_cash.review.";
    const DESK = "vcl_finance.petty_cash.desk_review.";
    const money = n => Number(n || 0).toLocaleString("en-KE", {minimumFractionDigits: 2, maximumFractionDigits: 2});
    const day = d => d ? String(d).slice(0, 10).split("-").reverse().join("/") : "—";
    const node = (tag, text, cls) => {
        const el = document.createElement(tag);
        if (text != null) el.textContent = text;
        if (cls) el.className = cls;
        return el;
    };
    function button(label, action, primary = false) {
        const b = node("button", label, "btn " + (primary ? "btn-primary" : "btn-default"));
        b.type = "button";
        b.addEventListener("click", action);
        return b;
    }
    function select(options, value) {
        const input = node("select", null, "form-control");
        options.forEach(([key, label]) => {
            const option = node("option", label);
            option.value = key;
            input.append(option);
        });
        input.value = value || "";
        return input;
    }
    function field(label, control, parent) {
        const group = node("label", null, "pc-field");
        group.append(node("span", label), control);
        parent.append(group);
        return group;
    }
    function input(value, placeholder = "") {
        const i = node("input", null, "form-control");
        i.value = value || "";
        i.placeholder = placeholder;
        return i;
    }
    function rpc(method, args, write = false) {
        return new Promise((resolve, reject) => frappe.call({
            method, args, type: write ? "POST" : "GET",
            callback: r => r.exc ? reject(new Error("The server refused this action.")) : resolve(r.message),
            error: () => reject(new Error("The request failed or was refused. Check the server message."))
        }));
    }
    function confirm(message) {
        return new Promise(resolve => frappe.confirm(frappe.utils.escape_html(message), () => resolve(true), () => resolve(false)));
    }
    function safeFile(value) {
        try {
            const u = new URL(value, location.origin);
            return u.origin === location.origin && /^\/(private\/)?files\//.test(u.pathname) ? u.href : null;
        } catch (_) { return null; }
    }
    function link(label, href) {
        const a = node("a", label);
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        return a;
    }
    const style = `
        .pc-desk {font-size: 13px; color: var(--text-color); padding: 12px 0 30px}
        .pc-desk .pc-toolbar,.pc-desk .pc-actions,.pc-desk .pc-stats {display:flex; align-items:end; gap:12px; flex-wrap:wrap; margin-bottom:12px}
        .pc-desk .pc-stats {align-items:stretch; border:1px solid var(--border-color); padding:12px; border-radius:8px; gap:24px}
        .pc-desk .pc-stat small,.pc-desk .pc-field>span {display:block;color:var(--text-muted);font-size:12px;margin-bottom:4px}
        .pc-desk .pc-stat strong {font-size:20px;font-weight:600;white-space:nowrap}
        .pc-desk .pc-field {display:block;font-weight:normal;margin:0;min-width:0}
        .pc-desk .pc-toolbar .pc-field {min-width:140px}
        .pc-desk .pc-layout {display:grid;grid-template-columns:minmax(0,1.6fr) minmax(320px,1fr);gap:14px;align-items:start}
        .pc-desk .pc-tablewrap {overflow:auto;border:1px solid var(--border-color);border-radius:8px}
        .pc-desk .pc-table {width:100%;margin:0;font-size:12px}
        .pc-desk th,.pc-desk td {padding:10px 8px;vertical-align:top;border-bottom:1px solid var(--border-color);text-align:left}
        .pc-desk th {background:var(--subtle-fg);font-weight:600;white-space:nowrap}
        .pc-desk tr.pc-group td {background:var(--subtle-fg);font-weight:600}
        .pc-desk tr.pc-selected td {background:var(--control-bg)}
        .pc-desk td small {display:block;color:var(--text-muted);margin-top:4px;overflow-wrap:anywhere}
        .pc-desk .pc-amount {white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums}
        .pc-desk .pc-rowopen {border:0;background:none;color:var(--text-color);font-weight:600;text-align:left;padding:0;text-decoration:underline;cursor:pointer}
        .pc-desk .pc-detail,.pc-desk .pc-posting {border:1px solid var(--border-color);border-radius:8px;padding:14px;min-width:0}
        .pc-desk .pc-detail {position:sticky;top:12px}
        .pc-desk .pc-title {font-size:17px;font-weight:600;margin:0 0 8px}
        .pc-desk .pc-detail .pc-field {margin-bottom:10px}
        .pc-desk .pc-receipt img {display:block;width:100%;max-height:260px;object-fit:contain;background:var(--subtle-fg);border:1px solid var(--border-color);margin:6px 0}
        .pc-desk .pc-receipt {margin:8px 0 14px}
        .pc-desk .pc-note {font-size:12px;color:var(--text-muted);margin:5px 0 10px;overflow-wrap:anywhere}
        .pc-desk .pc-warning {background:var(--subtle-fg);border-left:3px solid #b67f24;padding:9px;margin:8px 0;white-space:pre-wrap}
        .pc-desk .pc-error {color:var(--red-600);min-height:18px;white-space:pre-wrap}
        .pc-desk .pc-posting {margin-top:14px}
        .pc-desk .pc-bookgrid {display:grid;grid-template-columns:1fr 1fr;gap:16px}
        .pc-desk .pc-bookgrid>div+div {border-left:1px solid var(--border-color);padding-left:16px}
        .pc-desk .pc-qbo {background:#218838;border-color:#218838;color:white}
        .pc-desk .pc-search {display:grid;gap:6px;margin-bottom:10px}
        @media(max-width:1000px) {.pc-desk .pc-layout{grid-template-columns:1fr}.pc-desk .pc-detail{position:static}}
        @media(max-width:600px) {.pc-desk .pc-bookgrid{grid-template-columns:1fr}.pc-desk .pc-bookgrid>div+div{border-left:0;padding-left:0}}
    `;
    class ReviewPage {
        constructor(wrapper) {
            this.page = frappe.ui.make_app_page({parent: wrapper, title: "Petty Cash Accounting Review", single_column: true});
            this.root = node("div", null, "pc-desk");
            this.page.main[0].append(this.root);
            this.css = node("style", style);
            this.root.append(this.css);
            this.float = "Cash";
            this.week = "";
            this.weeks = [];
            this.filter = "pending";
            this.data = null;
            this.selected = null;
            this.busy = false;
            this.dirty = false;
            this.page.set_secondary_action("Refresh", () => this.change(() => this.reload()));
            this.reloadWeeks();
        }
        async change(action) {
            if (this.busy) return;
            if (this.dirty && !await confirm("Discard unsaved changes to this review line?")) { this.renderToolbar(); return; }
            this.dirty = false;
            await action();
        }
        async task(fn) {
            if (this.busy) return;
            this.busy = true;
            const controls = Array.from(this.root.querySelectorAll("button,input,select,textarea")).filter(x => !x.disabled);
            controls.forEach(x => x.disabled = true);
            this.root.setAttribute("aria-busy", "true");
            try { await fn(); }
            catch (e) { this.error(e.message || String(e)); }
            finally {
                this.busy = false;
                controls.filter(x => x.isConnected).forEach(x => x.disabled = false);
                this.root.removeAttribute("aria-busy");
            }
        }
        error(message) {
            if (!this.alert) {
                this.alert = node("div", "", "pc-error");
                this.root.append(this.alert);
            }
            this.alert.textContent = message;
            this.alert.setAttribute("role", "alert");
        }
        async reloadWeeks() {
            await this.task(async () => {
                this.data = null;
                this.selected = null;
                this.render();
                this.weeks = await rpc(REVIEW + "weeks", {float_name: this.float}) || [];
                const active = this.weeks.find(x => x.status !== "Approved") || this.weeks[0];
                this.week = active ? active.week_ending : "";
                await this.load();
            });
        }
        async reload() { await this.task(() => this.load()); }
        async load(next = false) {
            if (!this.week) { this.data = null; this.render(); return; }
            const value = await rpc(DESK + "status", this.args());
            this.data = value;
            const shown = this.visible();
            if (next || !shown.some(l => l.name === this.selected)) this.selected = shown[0]?.name || null;
            this.dirty = false;
            this.render();
        }
        args() { return {week_ending: this.week, float_name: this.float}; }
        visible() {
            const lines = this.data?.week.lines || [];
            return lines.filter(l => this.filter === "all" || (this.filter === "pending" ? !l.done && !l.posted : this.filter === "reviewed" ? l.done : l.posted));
        }
        renderToolbar() {
            const bar = this.bar;
            bar.replaceChildren();
            const f = select([["Cash","Cash"],["Hauz-Pay","Hauz-Pay (historical)"]], this.float);
            f.onchange = () => { const target = f.value; this.change(() => { this.float = target; this.week = ""; this.weeks = []; return this.reloadWeeks(); }); };
            const w = select(this.weeks.map(x => [x.week_ending, day(x.week_ending) + " · " + x.status]), this.week);
            w.onchange = () => { const target = w.value; this.change(() => { this.week = target; this.selected = null; this.data = null; this.render(); return this.reload(); }); };
            const view = select([["pending","To review"],["reviewed","Reviewed"],["posted","In ERPNext journal"],["all","All"]], this.filter);
            view.onchange = () => { const target = view.value; this.change(() => { this.filter = target; this.selected = this.visible()[0]?.name || null; this.render(); }); };
            field("Float", f, bar); field("Week ending", w, bar); field("Show", view, bar);
        }
        render() {
            this.root.replaceChildren(this.css);
            this.bar = node("div", null, "pc-toolbar");
            this.root.append(this.bar);
            this.renderToolbar();
            this.alert = node("div", "", "pc-error"); this.root.append(this.alert);
            if (!this.data) { this.root.append(node("p", "Select a week to review.", "pc-note")); return; }
            const wk = this.data.week;
            const stats = node("div", null, "pc-stats");
            const paid = wk.lines.filter(l => !l.cash_in).reduce((s,l) => s+l.amount, 0);
            const received = wk.lines.filter(l => l.cash_in).reduce((s,l) => s+l.amount, 0);
            [["Weekly reconciliation",wk.status],["Reviewed",wk.done + " / " + wk.count],["Pending review",wk.lines.filter(l=>!l.done&&!l.posted).length],
             ["Paid out","KES "+money(paid)],["Received","KES "+money(received)]].forEach(([k,v])=>{
                const item=node("div",null,"pc-stat");item.append(node("small",k),node("strong",v));stats.append(item);
             });
            this.root.append(stats);
            const layout = node("div", null, "pc-layout");
            this.tableWrap = node("div", null, "pc-tablewrap"); this.detail = node("div", null, "pc-detail");
            layout.append(this.tableWrap, this.detail); this.root.append(layout);
            this.renderTable(); this.renderDetail();
            this.renderPosting();
        }
        renderTable() {
            const table = node("table",null,"pc-table");
            const head=node("thead"), tr=node("tr");
            ["Date / transaction", "KES", "ERPNext account / state", "QuickBooks account / state"].forEach(k=>tr.append(node("th",k)));
            head.append(tr);table.append(head);
            const body=node("tbody"), groups=new Map();
            for (const l of this.visible()) {
                const key=JSON.stringify([l.kind,l.company,!!l.cash_in]);
                if(!groups.has(key)) groups.set(key,[]);
                groups.get(key).push(l);
            }
            for (const group of groups.values()) {
                const l=group[0], r=node("tr",null,"pc-group"), td=node("td",l.kind+" · "+l.company+" · "+(l.cash_in?"Received":"Paid out")+" · "+group.length+" · KES "+money(group.reduce((s,x)=>s+x.amount,0)));
                td.colSpan=4;r.append(td);body.append(r);
                for(const x of group){
                    const row=node("tr",null,x.name===this.selected?"pc-selected":"");
                    const open=node("button",x.recipient||x.notes||x.name,"pc-rowopen");open.type="button";
                    open.onclick=()=>this.change(()=>{this.selected=x.name;this.renderTable();this.renderDetail();});
                    const tx=node("td");tx.append(open,node("small",day(x.date)+" · "+x.name),node("small",x.done?"Reviewed":x.posted?"In journal; review flag incomplete":"To review"));
                    const erp=node("td",x.erp_account||"Select account");erp.append(node("small",x.books.erp?.state||"Not posted"));
                    const qb=node("td",x.in_qbo&&!x.cash_in&&!x.never_posts?(x.qbo_label||"Select account"):"Not applicable");
                    if(x.in_qbo&&!x.cash_in&&!x.never_posts)qb.append(node("small",x.books.qbo?.state||"Not staged"));
                    row.append(tx,node("td",(x.cash_in?"+":"")+money(x.amount),"pc-amount"),erp,qb);
                    body.append(row);
                }
            }
            if(!groups.size){const row=node("tr"),cell=node("td","No transactions in this view.");cell.colSpan=4;row.append(cell);body.append(row);}
            table.append(body);this.tableWrap.replaceChildren(table);
        }
        renderDetail() {
            const pane=this.detail; pane.replaceChildren();
            const wk=this.data.week,l=wk.lines.find(x=>x.name===this.selected);
            if(!l){pane.append(node("p","Select a transaction to review.","pc-note"));return;}
            pane.append(node("h3",l.recipient||l.notes||l.kind,"pc-title"),node("p",l.name+" · "+day(l.date)+" · KES "+money(l.amount),"pc-note"));
            if(l.notes && l.notes!==l.recipient) pane.append(node("p",l.notes));
            pane.append(node("p",(l.signed?"Signed":"Not signed")+" · "+(l.ticked?"Finance ticked":"Finance tick pending"),"pc-note"));
            (l.problems||[]).forEach(p=>pane.append(node("div",p,"pc-warning")));
            const photos=node("div",null,"pc-receipt");
            for(const [caption,value] of [["Petty cash slip",l.photo],["ETR receipt",l.photo_etr]]){
                const url=value&&safeFile(value);if(!url)continue;
                const a=link(caption,url), img=node("img");img.src=url;img.alt=caption; a.append(img);photos.append(a);
            }
            if(!photos.children.length)photos.append(node("p",l.cash_in?"No slip needed.":"No receipt photo attached.","pc-note"));
            pane.append(photos);
            const locked=l.posted, receipt=input(l.receipt_no,"Receipt / CU invoice number");
            field("Receipt number",receipt,pane);
            const vat=select([["","Not reviewed"],...wk.vat_treatments.map(t=>[t,t])], l.vat_fixed?"Not applicable":l.vat_treatment);
            if(l.vat_fixed&&!Array.from(vat.options).some(o=>o.value==="Not applicable")){const o=node("option","Not applicable");o.value="Not applicable";vat.append(o);vat.value="Not applicable";}
            field("VAT treatment",vat,pane);
            const amount=input("",money(l.vat_amount));amount.inputMode="decimal";field("VAT amount (optional override)",amount,pane);
            vat.disabled=amount.disabled=locked||l.vat_fixed; receipt.disabled=locked;
            let erpControl=null,qboId=l.qbo_account||"",qboText=null,reason=null;
            if(!l.never_posts){
                const host=node("div");pane.append(host);
                erpControl=frappe.ui.form.make_control({parent:$(host),df:{fieldtype:"Link",fieldname:"posting_account",label:"ERPNext account",options:"Account",read_only:locked?1:0,get_query:()=>({filters:{company:l.company,is_group:0}})},render_input:true});
                erpControl.set_value(l.erp_account||"");
                erpControl.$input?.on("input change",()=>{if(pane.contains(host))this.dirty=true;});
                pane.append(node("p",l.erp_proposed?"Posting map: "+l.erp_proposed:"No posting map account; choose the correct account.","pc-note"));
                if(l.in_qbo&&!l.cash_in){
                    const search=node("div",null,"pc-search");
                    qboText=input(l.qbo_label,"Search QuickBooks accounts");const results=select([["","Choose a matching account"]],"");
                    results.disabled=locked;qboText.disabled=locked;field("QuickBooks account",qboText,search);search.append(results);
                    const status=node("small",l.qbo_why||"Select an active account from search results.","pc-note");search.append(status);pane.append(search);
                    let serial=0,timer;
                    const lookup=()=>{const current=++serial;clearTimeout(timer);timer=setTimeout(async()=>{
                        try{const found=await rpc(REVIEW+"qbo_accounts",{txt:qboText.value});if(current!==serial||!search.isConnected)return;
                            results.replaceChildren(...[["","Choose a matching account"],...found.map(a=>[a.value,a.label])].map(([id,label])=>{const o=node("option",label);o.value=id;return o;}));}
                        catch(_){if(search.isConnected&&current===serial)status.textContent="Account search failed. Try again.";}
                    },250);};
                    qboText.oninput=()=>{qboId=qboText.value===l.qbo_label?(l.qbo_account||""):"";this.dirty=true;status.textContent="Select an account from results.";lookup();};
                    qboText.onfocus=lookup;
                    results.onchange=()=>{if(!results.value)return;qboId=results.value;qboText.value=results.selectedOptions[0].textContent;status.textContent="Account selected.";this.dirty=true;};
                } else pane.append(node("p","QuickBooks: not applicable to this transaction.","pc-note"));
                reason=input("","Required when changing the mapped ERPNext account");field("Account override reason",reason,pane);reason.disabled=locked;
            } else pane.append(node("p","Excluded cash receipt; no accounting posting.","pc-note"));
            for(const i of [receipt,vat,amount,reason])if(i)i.addEventListener("input",()=>this.dirty=true);
            if(locked){pane.append(node("div","This line is linked to a journal. Existing reversal / amendment controls apply.","pc-warning"));if(l.books.erp?.journal)pane.append(link("Open ERPNext journal", "/app/journal-entry/"+encodeURIComponent(l.books.erp.journal)));return;}
            const actions=node("div",null,"pc-actions");
            actions.append(button(wk.finance?"Approve & next":"Save coding & next",()=>this.task(async()=>{
                const erp=erpControl?.get_value()||"";
                if(!l.vat_fixed&&!vat.value)throw Error("Select the VAT treatment.");
                if(!l.never_posts&&!erp)throw Error("Select the ERPNext account.");
                if(l.erp_proposed&&erp!==l.erp_proposed&&!reason?.value.trim())throw Error("Give the reason for the account override.");
                if(l.in_qbo&&!l.cash_in&&!l.never_posts&&!qboId)throw Error("Select the QuickBooks account from the results.");
                const v=amount.value.trim().replace(/,/g,"");
                if(v!==""&&(!Number.isFinite(Number(v))||Number(v)<0||Number(v)>l.amount))throw Error("Enter a valid VAT amount.");
                await rpc(REVIEW+"save_line",{entry:l.name,receipt_no:receipt.value,vat_treatment:l.vat_fixed?null:vat.value,vat_amount:(!l.vat_fixed&&v!=="")?v:null,
                    erp_account:l.never_posts?null:erp,qbo_account:qboId||null,reason:reason?.value||null,done:1},true);
                this.dirty=false;await this.load(true);frappe.show_alert({message:wk.finance?"Review saved":"Coding saved; Finance tick pending",indicator:"green"});
            }),true));
            if(l.done&&wk.finance)actions.append(button("Undo review",()=>this.task(async()=>{
                if(!await confirm("Remove the Finance review tick for "+l.name+"?"))return;
                await rpc(REVIEW+"save_line",{entry:l.name,done:0},true);this.dirty=false;await this.load();
            })));
            pane.append(actions);
        }
        renderPosting(){
            const wk=this.data.week,q=this.data.quickbooks,readiness=this.data.readiness;
            const p=node("section",null,"pc-posting");p.append(node("h3","Posting & reconciliation","pc-title"));
            const grid=node("div",null,"pc-bookgrid"),erp=node("div"),qb=node("div");
            erp.append(node("h4","ERPNext"),node("p","Create the weekly draft from reviewed lines. Submit through the existing Journal Entry / weekly approval workflow.","pc-note"));
            const journals=new Map();
            for(const l of wk.lines)if(l.books.erp)journals.set(l.books.erp.journal,l.books.erp.state);
            for(const [name,state] of journals){const r=node("p");r.append(link(name,"/app/journal-entry/"+encodeURIComponent(name)),document.createTextNode(" · "+state));erp.append(r);}
            const ready=wk.lines.filter(l=>l.done&&!l.posted&&!l.never_posts&&l.state==="ready").length;
            const post=button("Create / update ERPNext draft ("+ready+")",()=>this.change(()=>this.task(async()=>{
                if(!await confirm("Add "+ready+" reviewed transactions to the existing weekly draft journal(s)? Nothing is submitted by this action."))return;
                const result=await rpc(REVIEW+"post_done",this.args(),true);await this.load();
                frappe.show_alert({message:result.posted+" lines added to draft journal(s)",indicator:"green"});
            })),true);
            post.disabled=!wk.finance||!ready||!!q?.approved||!!q?.pushed;erp.append(post);
            if(q?.approved||q?.pushed)erp.append(node("p","QuickBooks authorized or posted: reconcile before adding further lines.","pc-warning"));
            erp.append(node("p","Weekly cash count and final approval remain on the existing sheet.","pc-note"),link("Open weekly reconciliation / approval","/petty-cash/sheet?name="+encodeURIComponent(wk.sheet)));
            qb.append(node("h4","QuickBooks"),node("p",readiness.eligible+" eligible expenses · KES "+money(readiness.amount),"pc-note"));
            const state=q?.pushed?"Posted":q?.approved?(q.error_message?"Approved · runner error":"Approved · awaiting runner"):q?"Staged · awaiting approval":"Not staged";
            qb.append(node("p",state));
            if(q){qb.append(link(q.name,"/app/qbo-petty-cash-journal/"+encodeURIComponent(q.name)),node("p","Staged: "+q.entry_count+" expenses · KES "+money(q.total_out),"pc-note"));
                if(q.qbo_journal_id)qb.append(node("p","QuickBooks reference: "+q.qbo_journal_id));
                if(q.block_reason)qb.append(node("p",q.block_reason,"pc-warning"));
                if(q.error_message)qb.append(node("p",q.error_message,"pc-warning"));}
            readiness.reasons.forEach(r=>qb.append(node("p",r,"pc-warning")));
            qb.append(node("p",this.data.overlap,"pc-warning"));
            const actions=node("div",null,"pc-actions");
            const stage=button(q?"Restage QuickBooks expense":"Stage QuickBooks expense",()=>this.change(()=>this.task(async()=>{
                if(!await confirm("Prepare the weekly QuickBooks expense without authorizing the push?"))return;
                await rpc(DESK+"stage_quickbooks",this.args(),true);await this.load();
            })));
            stage.disabled=!wk.finance||!!readiness.reasons.length||!!q?.approved||!!q?.pushed;actions.append(stage);
            const approve=button("Approve for QuickBooks push",()=>this.change(()=>this.task(async()=>{
                if(!await confirm("Authorize the existing runner to push "+q.entry_count+" expenses, KES "+money(q.total_out)+", to QuickBooks? Confirm you have checked this week for VAT-workbook purchases and duplicate expenses. This is a live accounting action."))return;
                await rpc(DESK+"approve_quickbooks",{...this.args(),expected_hash:q.payload_hash,overlap_checked:1},true);await this.load();
            })),true);
            approve.classList.add("pc-qbo");
            approve.disabled=!wk.finance||!!readiness.reasons.length||!q||!!q.approved||!!q.pushed||!!q.block_reason;actions.append(approve);
            qb.append(actions,node("p","The existing CommandCentre runner posts the approved expense; refresh to verify the QuickBooks reference.","pc-note"));
            grid.append(erp,qb);p.append(grid);this.root.append(p);
        }
    }
    frappe.pages[ROUTE].on_page_load = wrapper => { wrapper.pc_review = new ReviewPage(wrapper); };
})();
