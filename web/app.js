/* lewei-vh 前端：原生 JS 单页（无构建、无外部依赖） */
'use strict';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = (v, d = 1) => (v == null || isNaN(v) ? '—' : (v * 100).toFixed(d) + '%');
const usd = (v) => (v == null ? '—' : '$' + Math.round(v).toLocaleString());
const num = (v) => (v == null ? '—' : Math.round(v).toLocaleString());
const cls = (v, lo) => (v == null ? '' : v < 0 ? 'neg' : lo != null && v < lo ? 'wn' : 'pos');
const S = { user: null, route: '', riskF: { parent: '', typ: '' }, homeTab: 'todo' };

function toast(msg, err) { const d = document.createElement('div'); d.textContent = msg; if (err) d.className = 'err'; $('toasts').appendChild(d); setTimeout(() => d.remove(), 2400); }

async function api(path, body) {
  const r = await fetch('/api/' + path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  let d = {};
  try { d = await r.json(); } catch (e) { d = { error: '服务返回异常' }; }
  if (r.status === 401 && d.login) { S.user = null; renderLogin(); throw new Error('请先登录'); }
  if (d.error) throw new Error(d.error);
  return d;
}

/* ---------------- 登录 ---------------- */
function renderLogin() {
  $('nav').hidden = true; $('logout').hidden = true; $('who').textContent = '未登录';
  $('app').innerHTML = `<div class="card login"><h1>登录</h1><div class="note" style="margin-top:6px">使用原系统的账号密码（只读校验，不修改原系统）</div>
    <label class="note" style="display:block;margin-top:14px">用户名<input id="lu" autocomplete="username"></label>
    <label class="note" style="display:block;margin-top:10px">密码<input id="lp" type="password" autocomplete="current-password"></label>
    <button class="btn pri" id="lb" style="width:100%;margin-top:16px">登录</button></div>`;
  const go = async () => { try { const d = await api('login', { username: $('lu').value, password: $('lp').value }); S.user = d.user; boot(); } catch (e) { toast(e.message, 1); } };
  $('lb').onclick = go; $('lp').onkeydown = (e) => { if (e.key === 'Enter') go(); };
}

async function boot() {
  try { const d = await api('me'); S.user = d.user; } catch (e) { return; }
  $('nav').hidden = false; $('logout').hidden = false;
  $('who').textContent = S.user.name + ' · ' + ({ admin: '管理员', manager: '经理', shop: '店长', operator: '运营', pm: '企划', ad: '广告' }[S.user.role] || S.user.role);
  api('system').then((d) => { $('asof').textContent = '数据至 ' + d.data_date + (d.rust.rust ? ' · Rust 内核' : ''); }).catch(() => {});
  route();
}

/* ---------------- 路由 ---------------- */
const ROUTES = {};
async function route() {
  if (!S.user) return;
  const h = location.hash.replace(/^#\/?/, '') || 'home';
  const [k, ...rest] = h.split('/').map(decodeURIComponent);
  S.route = k;
  document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('on', a.dataset.k === k));
  const fn = ROUTES[k] || ROUTES.home;
  $('app').innerHTML = '<div class="empty">加载中…</div>';
  try { await fn(rest); } catch (e) { if (e.message !== '请先登录') $('app').innerHTML = `<div class="empty">出错了：${esc(e.message)}</div>`; }
}
window.addEventListener('hashchange', route);

/* ---------------- 工作台 ---------------- */
ROUTES.home = async () => {
  const d = await api('home');
  const t = d.total || {};
  const tabs = [['todo', '待我处理'], ['review', '待我审核'], ['flow', '我发起 · 流转中']];
  const cnt = (k) => d.items.filter((x) => x.tab === k).length;
  const list = d.items.filter((x) => x.tab === S.homeTab);
  const MC = { 风险机遇: 't-risk', 广告需求: 't-ad', 企划定价: 't-blue', 月度计划: 't-blue', 价格变动: 't-warn', 费用问题单: 't-warn', 包装: 't-ok', 市场信号: 't-ad' };
  $('app').innerHTML = `<div class="row" style="align-items:flex-end"><div><h1>${esc(S.user.name)} · 工作台</h1><div class="note" style="margin-top:4px">只放需要人动手的事；系统自动处理的不打扰你 · 指标区间 ${d.from} ~ ${d.to}（近 30 天）</div></div><div class="sp"></div>
      <span class="tag t-risk">逾期 ${d.items.filter((x) => x.late).length}</span></div>
    <div class="grid4" style="margin-top:14px">
      <div class="card kpi"><div class="l">广告后利润率</div><div class="v ${cls(t.margin)}">${pct(t.margin)}</div><div class="n">${d.rows} 个父SKU · 销售额 ${usd(t.sales)}</div></div>
      <div class="card kpi"><div class="l">TACOS</div><div class="v">${pct(t.tacos)}</div><div class="n">广告费 ${usd(t.ad)}</div></div>
      <div class="card kpi"><div class="l">回款率</div><div class="v">${pct(t.collect_rate)}</div><div class="n">回款 ${usd(t.collect)}</div></div>
      <div class="card kpi"><div class="l">低于定位区间 / 需定位复核</div><div class="v ${t.below ? 'neg' : ''}">${t.below || 0} / ${t.review || 0}</div><div class="n">按广告后利润率</div></div>
    </div>
    <div class="card" style="margin-top:12px;border-style:dashed;display:flex;gap:10px;align-items:center;flex-wrap:wrap"><b>系统已自动处理，不打扰你</b><span class="note">近 30 天：风险点指标恢复自动关闭 ${d.auto.ro_auto} · 包装任务系统核对自动关闭 ${d.auto.pack_auto}</span></div>
    <div class="card inbox" style="margin-top:12px;padding:0;overflow:hidden">
      <div class="row" style="padding:10px 14px;border-bottom:1px solid var(--line2)"><div class="seg">${tabs.map(([k, n]) => `<button data-t="${k}" class="${k === S.homeTab ? 'on' : ''}">${n} <b>${cnt(k)}</b></button>`).join('')}</div><div class="sp"></div><span class="note">按严重度 × 次数 × 等待时长综合排序</span></div>
      ${list.map((x) => `<div class="it" data-l="${esc(x.link)}"><span class="bar" style="background:${x.late ? '#DC2626' : x.age > 24 ? '#F59E0B' : '#E2E8F0'}"></span>
        <div style="flex:1;min-width:0"><div class="row" style="gap:6px"><span class="tag ${MC[x.mod] || 't-mute'}">${esc(x.mod)}</span><b>${esc(x.title)}</b></div><div class="note" style="margin-top:3px">${esc(x.sub)}</div></div>
        <span class="note" style="white-space:nowrap;${x.late ? 'color:var(--risk);font-weight:700' : ''}">${x.age ? (x.age > 48 ? Math.round(x.age / 24) + ' 天' : Math.round(x.age) + ' 小时') : ''}</span></div>`).join('') || '<div class="empty">这一栏没有事项</div>'}
    </div>`;
  $('app').querySelectorAll('[data-t]').forEach((b) => (b.onclick = () => { S.homeTab = b.dataset.t; ROUTES.home(); }));
  $('app').querySelectorAll('[data-l]').forEach((b) => (b.onclick = () => { location.hash = b.dataset.l; }));
};

/* ---------------- 经营看板 ---------------- */
ROUTES.board = async (rest) => {
  const days = rest[0] || '90';
  const d = await api('board?days=' + days);
  const t = d.total;
  const mm = {}; d.months.forEach((x) => { (mm[x.site + '|' + x.parent] = mm[x.site + '|' + x.parent] || []).push(x); });
  $('app').innerHTML = `<div class="row"><h1>经营看板</h1><span class="note">${d.from} ~ ${d.to} · 利润率一律按广告后（快照利润 − 广告费）</span><div class="sp"></div>
      <div class="seg">${['30', '60', '90'].map((x) => `<button class="${x === days ? 'on' : ''}" data-d="${x}">近 ${x} 天</button>`).join('')}</div></div>
    <div class="grid4" style="margin-top:12px">
      <div class="card kpi"><div class="l">销售额</div><div class="v">${usd(t.sales)}</div><div class="n">销量 ${num(t.units)}</div></div>
      <div class="card kpi"><div class="l">广告后利润率</div><div class="v ${cls(t.margin)}">${pct(t.margin)}</div><div class="n">广告前 ${pct(t.sales ? t.profit / t.sales : null)}</div></div>
      <div class="card kpi"><div class="l">TACOS</div><div class="v">${pct(t.tacos)}</div><div class="n">广告费 ${usd(t.ad)}</div></div>
      <div class="card kpi"><div class="l">回款率</div><div class="v">${pct(t.collect_rate)}</div><div class="n">低于区间 ${t.below} · 定位复核 ${t.review}</div></div></div>
    <div class="card" style="margin-top:12px;overflow-x:auto"><table class="t"><thead><tr><th>站点 · 父SKU</th><th class="r">销售额</th><th class="r">广告前</th><th class="r">TACOS</th><th class="r">广告后利润率</th><th>定位区间</th><th>近 3 月广告后</th><th class="r">回款率</th><th class="r">可用天数</th><th></th></tr></thead><tbody>
    ${d.rows.map((r) => `<tr class="click" data-s="${esc(r.site)}" data-p="${esc(r.parent)}"><td><b class="mono">${esc(r.parent)}</b><div class="note">${esc(r.site)}</div></td>
      <td class="r">${usd(r.sales)}</td><td class="r">${pct(r.margin_pre)}</td><td class="r">${pct(r.tacos)}</td><td class="r ${cls(r.margin, r.lo)}">${pct(r.margin)}</td>
      <td>${r.pos ? esc(r.pos) + ' ' + pct(r.lo, 0) + '–' + pct(r.hi, 0) : '<span class="note">未设定位</span>'}</td>
      <td>${(mm[r.site + '|' + r.parent] || []).map((x) => `<span class="note">${x.month.slice(5)}月</span> <span class="${cls(x.margin, r.lo)}">${pct(x.margin)}</span>`).join('　')}</td>
      <td class="r">${pct(r.collect_rate)}</td><td class="r ${r.cover > 120 ? 'neg' : ''}">${r.cover == null ? '—' : r.cover}</td>
      <td>${r.review ? '<span class="tag t-risk">定位复核</span>' : r.state === '低于区间' ? '<span class="tag t-warn">低于区间</span>' : r.state === '区间内' ? '<span class="tag t-ok">区间内</span>' : ''}</td></tr>`).join('') || '<tr><td colspan="10" class="empty">没有数据</td></tr>'}
    </tbody></table></div>`;
  $('app').querySelectorAll('[data-d]').forEach((b) => (b.onclick = () => { location.hash = '#/board/' + b.dataset.d; }));
  $('app').querySelectorAll('tr[data-p]').forEach((tr) => (tr.onclick = () => { location.hash = '#/sku/' + encodeURIComponent(tr.dataset.s) + '/' + encodeURIComponent(tr.dataset.p); }));
};

/* ---------------- 风险机遇 ---------------- */
const SEV = { critical: ['严重', '#FDE2E2', '#B42318'], heavy: ['较重', '#FEF0E1', '#B54708'], normal: ['一般', '#FEF7C3', '#854A0E'], minor: ['轻微', '#F2F4F7', '#475467'], opp: ['机遇', '#DCFCE7', '#166534'] };
const STC = { open: 't-warn', pending: 't-warn', ignore_pending: 't-warn', approved: 't-blue', queued: 't-blue', matched: 't-ok', executing: 't-ok', adreq: 't-ad', rejected: 't-risk', closed: 't-mute', ignored: 't-mute' };
const sevTag = (s) => { const v = SEV[s] || SEV.normal; return `<span class="tag" style="background:${v[1]};color:${v[2]}">${v[0]}</span>`; };
ROUTES.risk = async (rest) => {
  const d = await api('risk');
  const F = S.riskF;
  const all = d.cases;
  const parents = [...new Set(all.map((c) => c.parentsku))].sort();
  const fit = all.filter((c) => (!F.parent || c.parentsku === F.parent) && (!F.typ || c.typ === F.typ));
  const COLS = [['待制定措施', 'open · rejected', ['open', 'rejected']], ['待店长审核', 'pending · ignore_pending', ['pending', 'ignore_pending']], ['价格队列', 'approved · queued', ['approved', 'queued']], ['执行中 · 待关闭', 'executing · matched · adreq', ['executing', 'matched', 'adreq']], ['已关闭 / 已忽略（近 14 天）', 'closed · ignored', ['closed', 'ignored']]];
  $('app').innerHTML = `<div class="row"><h1>风险机遇中心</h1><span class="note">t_ro_case / t_ro_issue · ${all.length} 条 · ${d.write ? '<b style="color:var(--risk)">写回模式：操作会更新 t_ro_case</b>' : '演示模式：操作只记在本应用，不改原数据'}</span></div>
    <div class="row" style="margin-top:10px"><span class="note">父SKU</span><div class="seg">${[''].concat(parents).map((p) => `<button data-p="${esc(p)}" class="${p === F.parent ? 'on' : ''}">${p || '全部'} <span class="note">${all.filter((c) => !p || c.parentsku === p).length}</span></button>`).join('')}</div>
      <span class="note">类型</span><div class="seg">${[['', '全部'], ['risk', '风险'], ['opp', '机遇'], ['adj', '调价']].map(([k, n]) => `<button data-ty="${k}" class="${k === F.typ ? 'on' : ''}">${n}</button>`).join('')}</div></div>
    <div style="overflow-x:auto;margin-top:12px"><div class="board5">${COLS.map(([n, sub, sts]) => { const cs = fit.filter((c) => sts.includes(c.status)); return `<section class="col"><div style="padding:2px 4px 8px"><b>${n}</b> <span class="note mono">${cs.length}</span><div class="note" style="font-size:11px">${sub}</div></div>
      ${cs.map((c) => `<button class="rc" data-id="${c.id}" style="border-left:3px solid ${(SEV[c.sev] || SEV.normal)[2]}"><div class="row" style="gap:4px">${sevTag(c.sev)}<span class="tag ${c.typ === 'opp' ? 't-ok' : 't-mute'}">${esc(c.kind_name)}</span>${c.level > 1 ? `<b style="font-size:11px;color:var(--warn)">×${c.level}</b>` : ''}${c.demo ? '<span class="tag t-blue">演示改动</span>' : ''}<span class="sp"></span><span class="note mono">#${c.id}</span></div>
        <div class="mono" style="font-weight:700;margin-top:6px">${esc(c.parentsku)}</div><div style="font-size:12px;color:var(--ink2)">${esc(c.obj)}</div><div class="note" style="margin-top:4px;line-height:1.5">${esc(c.brief)}</div>
        <div class="row" style="justify-content:space-between;margin-top:8px"><span class="tag ${STC[c.status] || 't-mute'}">${esc(c.status_cn)}</span><span class="note">${esc(c.hold)} · ${String(c.created_at || '').slice(5, 10)}</span></div></button>`).join('')}</section>`; }).join('')}</div></div>`;
  $('app').querySelectorAll('[data-p]').forEach((b) => (b.onclick = () => { F.parent = b.dataset.p; ROUTES.risk(); }));
  $('app').querySelectorAll('[data-ty]').forEach((b) => (b.onclick = () => { F.typ = b.dataset.ty; ROUTES.risk(); }));
  $('app').querySelectorAll('[data-id]').forEach((b) => (b.onclick = () => openRisk(b.dataset.id)));
  if (rest[0]) openRisk(rest[0]);
};

const ML = { cover: ['可售天数', '天'], stock: ['库存', '件'], daily7: ['近7天日均', '件'], price7: ['近7天均价', '$'], units7: ['近7天销量', '件'], reserved: ['预留', '件'], tacos: ['TACOS', '%'], cap: ['TACOS 上限', '%'], lo: ['定位下限', '%'], hi: ['定位上限', '%'], pre_ad: ['广告前利润率', '%'], ad7: ['近7天广告费', '$'], lead: ['是否引流款', 'b'], ad_days: ['广告天数', '天'], p7: ['近7天均价', '$'], plc: ['企划价', '$'], band: ['允许区间', '$'], dev: ['偏离企划价', '%'], season: ['季节', ''], shop: ['店长执行价', '$'], gap: ['颜色价差', '%'], rate: ['退货率', '%'], ind: ['行业退货率', '%'], ind_src: ['行业值来源', ''], returns: ['退货件数', '件'], units90: ['近90天销量', '件'], margin7: ['近7天利润率', '%'], pos: ['定位', ''], style: ['款式', ''] };
function fmtM(kind, k, v) {
  if (v == null) return '—';
  if (kind === 'color_gap' && (k === 'hi' || k === 'lo') && Array.isArray(v)) return v[0] + ' $' + v[1];
  const u = (ML[k] || [k, ''])[1];
  if (Array.isArray(v)) return v.map((x) => (u === '$' ? '$' + x : typeof x === 'object' ? JSON.stringify(x) : x)).join(' – ');
  if (typeof v === 'object') return JSON.stringify(v);
  if (u === '%') return (v * 100).toFixed(1) + '%';
  if (u === '$') return '$' + v;
  if (u === 'b') return v ? '是' : '否';
  return v + (u ? ' ' + u : '');
}
const full = (t) => (t ? String(t).replace('T', ' ').slice(0, 16) : '—');
async function openRisk(id) {
  const d = await api('risk/detail?id=' + id);
  const c = d.case, R = d.rel;
  const m0 = (c.issues[0] || {}).metrics || {};
  const metrics = Object.keys(m0).filter((k) => k !== 'kids').map((k) => [c.kind === 'color_gap' && (k === 'hi' || k === 'lo') ? (k === 'hi' ? '最高价子SKU' : '最低价子SKU') : (ML[k] || [k])[0], fmtM(c.kind, k, m0[k]), (k === 'margin7' || k === 'pre_ad' || k === 'dev') && m0[k] < 0]);
  const kids = Array.isArray(m0.kids) ? m0.kids : [];
  const mx = Math.max(1, ...kids.map((x) => x[1]));
  const pl = c.plan && typeof c.plan === 'object' ? c.plan : null;
  const pk = pl && pl.kids ? Object.entries(pl.kids) : [];
  const res = c.result && typeof c.result === 'object' ? c.result : null;
  const logs = (Array.isArray(c.log) ? c.log : []).slice().reverse();
  const flow = [['提交人', c.submitted_by], ['提交时间', full(c.submitted_at)], ['审核人', c.reviewed_by], ['审核时间', full(c.reviewed_at)], ['审核意见', c.review_note], ['申请忽略人', c.ignore_by], ['忽略原因', c.ignore_reason], ['忽略前状态', c.prev_status], ['价格队列号', c.queuecode], ['提交队列', c.queued_by ? c.queued_by + ' · ' + full(c.queued_at) : null], ['匹配时间', full(c.matched_at)], ['关闭人', c.closed_by], ['关闭时间', full(c.closed_at)], ['关闭说明', c.close_note], ['运营反馈', c.feedback]];
  const raw = Object.keys(c).filter((k) => !['issues', 'kind_name', 'typ', 'sev', 'status_cn', 'obj', 'hold', '_demo'].includes(k));
  const P = R.people || {};
  const host = document.createElement('div');
  host.innerHTML = `<div class="drawer-bg"></div><aside class="drawer">
    <div class="hd"><div class="row" style="gap:6px"><span class="mono note">#${c.id}</span>${sevTag(c.sev)}<span class="tag ${c.typ === 'opp' ? 't-ok' : 't-mute'}">${esc(c.kind_name)}</span><span class="tag ${STC[c.status] || 't-mute'}">${esc(c.status_cn)}</span>${c.level > 1 ? `<b style="color:var(--warn);font-size:12px">再次预警 ×${c.level}</b>` : ''}<span class="sp"></span><button class="btn" data-x>关闭</button></div>
      <h2 style="margin-top:8px;font-size:18px"><span class="mono">${esc(c.parentsku)}</span> · ${esc(c.obj)}</h2>
      <div class="note">${esc(c.site)} · 创建 ${full(c.created_at)} · 更新 ${full(c.updated_at)} · 当前在 ${esc(c.hold)} 手里</div>
      <div class="row" style="margin-top:10px">${d.actions.map((a) => `<button class="btn ${['submit', 'approve', 'queued', 'close', 'ignore_ok', 'ad_done', 'matched'].includes(a.key) ? 'pri' : ['ignore', 'reject', 'ignore_no'].includes(a.key) ? 'red' : ''}" data-a="${a.key}">${esc(a.name)}</button>`).join('')}
        <input id="rnote" placeholder="说明 / 审核意见（可选）" style="flex:1;min-width:180px;height:34px;border:1px solid var(--line);border-radius:8px;padding:0 10px">
        <a class="btn" style="display:flex;align-items:center" href="#/sku/${encodeURIComponent(c.site)}/${encodeURIComponent(c.parentsku)}">单品全貌</a></div>
      <div class="note" style="margin-top:6px">${d.actions.length ? '按你在这个父SKU 上的岗位显示可做的操作；' + (d.write ? '会写回 t_ro_case。' : '演示模式，只记在本应用。') : '当前状态由 ' + esc(c.hold) + ' 处理。'}</div></div>
    <div class="bd">
      <section class="card"><div class="row"><b>诊断指标</b><span class="note">t_ro_issue.metrics · ${c.issues.length} 条问题</span></div>
        <div class="kv" style="margin-top:8px">${metrics.map(([k, v, bad]) => `<div><div class="k">${esc(k)}</div><div class="v" style="${bad ? 'color:var(--risk)' : ''}">${esc(v)}</div></div>`).join('') || '<div class="note">无指标</div>'}</div>
        ${kids.length ? `<div style="margin-top:10px"><div class="note">各子SKU（颜色）价格</div>${kids.map((x) => `<div class="row" style="gap:8px;padding:2px 0"><span class="mono" style="width:150px;font-size:12px">${esc(x[0])}</span><span class="b" style="display:inline-block;height:8px;border-radius:4px;background:#99F6E4;width:${Math.round(x[1] / mx * 240)}px"></span><span>$${x[1]}</span></div>`).join('')}</div>` : ''}
        <div style="margin-top:10px;border-top:1px dashed var(--line);padding-top:6px">${c.issues.map((i) => `<div class="note">问题 #${i.id} · ${esc(i.typ)} · 第 ${i.n} 次 · ${i.status === 'open' ? '未关闭' : '已关闭'} · 首次 ${esc(i.first_at)} · 最近 ${esc(i.last_at)}${i.cooldown_until ? ' · 冷却至 ' + esc(i.cooldown_until) : ''}</div>`).join('')}</div></section>
      <section class="card"><div class="row"><b>销售策略 / 处理方案</b><span class="note">t_ro_case.plan</span></div>
        ${pk.length ? `<div style="overflow-x:auto"><table class="t" style="margin-top:6px"><thead><tr><th>子SKU</th><th>新售价</th><th>促销 %</th><th>促销期</th><th>TACOS %</th><th>广告 $/天</th><th>说明</th></tr></thead><tbody>${pk.map(([k, x]) => `<tr><td class="mono">${esc(k)}</td><td><b>${x.new_price ? '$' + esc(x.new_price) : '—'}</b></td><td>${esc(x.promo ?? '—')}</td><td>${x.promo_from ? esc(x.promo_from) + ' ~ ' + esc(x.promo_to) : '—'}</td><td>${esc(x.tacos ?? '—')}</td><td>${esc(x.ad_daily ?? '—')}</td><td>${esc(x.note || '')}</td></tr>`).join('')}</tbody></table></div>
          <div class="note" style="margin-top:6px">执行期 ${esc(pl.exec_from || '—')} ~ ${esc(pl.exec_to || '—')} · 跳过价格队列 ${pl.skip_price_queue === true ? '是' : pl.skip_price_queue === false ? '否' : '—'} · 结论 ${esc({ resolved: '已解决', data_abnormal: '数据异常' }[pl.resolve_kind] || pl.resolve_kind || '—')} · ${esc(pl.note || '')}</div>` : '<div class="note" style="margin-top:6px">还没有方案。</div>'}</section>
      <section class="card"><b>审核 · 忽略 · 关闭 · 价格队列</b><div class="kv" style="grid-template-columns:repeat(2,minmax(0,1fr));margin-top:8px">${flow.map(([k, v]) => `<div><div class="k">${k}</div><div class="v" style="font-weight:600">${esc(v == null || v === '' ? '—' : v)}</div></div>`).join('')}</div></section>
      <section class="card"><b>执行与效果评估</b><div class="note" style="margin-top:6px;line-height:1.8">执行期 ${esc(c.exec_from || '—')} ~ ${esc(c.exec_to || '—')} · 评估时间 ${full(c.eval_at)}<br>${res ? `对比基期 ${esc((res.base || []).join(' ~ '))} · 数据截至 ${esc(res.as_of || '—')} · ${res.final ? '已定稿' : res.pending ? '等待数据' : '评估中'}${res.score != null ? ' · 得分 ' + esc(res.score) + ' ' + esc(res.grade || '') : ''}<br>${esc(res.note || '')}` : '执行结束后系统按利润快照自动评分'}</div></section>
      <section class="card"><div class="row"><b>留痕</b><span class="note">t_ro_case.log · ${logs.length} 条</span></div><div class="log" style="margin-top:8px">${logs.map((l) => `<div><div class="note"><span class="mono">${esc(l.at)}</span> · <b style="color:${l.by === '系统' ? '#475569' : 'var(--ok)'}">${esc(l.by)}</b></div><div>${esc(l.act)}</div>${l.note ? `<div class="note" style="background:#F8FAFC;border-radius:6px;padding:4px 8px;margin-top:3px">${esc(l.note)}</div>` : ''}</div>`).join('')}</div></section>
      <section class="card"><div class="row"><b>同父SKU 关联信息</b></div>
        <div class="kv" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-top:8px">${[['定位区间', R.pos ? R.pos + ' ' + pct(R.lo, 0) + '–' + pct(R.hi, 0) : '未设定'], ['近 90 天广告后利润率', pct(R.margin90)], ['TACOS', pct(R.tacos90)], ['可用天数', R.cover ?? '—'], ['企划定价方案', R.plc || '无'], ['未关闭风险机遇', R.ro_open + ' / 共 ' + R.ro_total], ['费用问题单未解决', R.fee_open], ['包装任务未关闭', R.pack_open], ['价格变动未核对', R.lp_open], ['广告需求（执行 / 总）', R.adreq_done + ' / ' + R.adreq]].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${esc(v)}</div></div>`).join('')}</div>
        <div class="note" style="margin-top:8px">${Object.entries(P).filter(([, v]) => v).map(([k, v]) => esc(k) + '：' + esc(v)).join(' · ')}</div>
        ${(R.mg || []).map((x) => `<div class="note">· 管控预警：${esc(x)}</div>`).join('')}</section>
      <section class="card"><details><summary style="cursor:pointer;font-weight:700">查看全部字段（t_ro_case 原始值）</summary><div class="mono" style="font-size:11.5px;margin-top:8px">${raw.map((k) => `<div style="display:grid;grid-template-columns:140px 1fr;gap:8px;padding:3px 0;border-bottom:1px solid var(--line2)"><span class="note">${esc(k)}</span><span style="word-break:break-all">${esc(c[k] == null ? 'NULL' : typeof c[k] === 'object' ? JSON.stringify(c[k]) : c[k])}</span></div>`).join('')}</div></details></section>
    </div></aside>`;
  document.body.appendChild(host);
  const close = () => host.remove();
  host.querySelector('.drawer-bg').onclick = close; host.querySelector('[data-x]').onclick = close;
  host.querySelectorAll('[data-a]').forEach((b) => (b.onclick = async () => {
    try { const r = await api('risk/act', { id: c.id, action: b.dataset.a, note: host.querySelector('#rnote').value }); toast(b.textContent + ' → ' + r.status_cn + (r.write ? '' : '（演示）')); close(); if (S.route === 'risk') { await ROUTES.risk(); openRisk(c.id); } } catch (e) { toast(e.message, 1); }
  }));
}

/* ---------------- 单品全貌 ---------------- */
ROUTES.sku = async (rest) => {
  if (!rest[1]) {
    const b = await api('board?days=90');
    $('app').innerHTML = `<h1>单品全貌</h1><div class="note" style="margin:6px 0 12px">选一个父SKU，或在顶部搜索框输入父SKU 回车</div><div class="card">${b.rows.map((r) => `<a class="btn" style="display:inline-flex;align-items:center;margin:4px" href="#/sku/${encodeURIComponent(r.site)}/${encodeURIComponent(r.parent)}">${esc(r.site)} · <span class="mono">${esc(r.parent)}</span></a>`).join('') || '<div class="empty">没有数据</div>'}</div>`;
    return;
  }
  const d = await api('sku?site=' + encodeURIComponent(rest[0]) + '&parent=' + encodeURIComponent(rest[1]));
  const m = d.m || {}, pos = d.pos || {}, inv = d.inv || {};
  const P = d.people || {};
  $('app').innerHTML = `<div class="row"><a href="#/sku" class="note">← 单品全貌</a></div>
    <div class="row" style="margin-top:6px"><h1 class="mono">${esc(d.parent)}</h1><span class="tag t-mute">${esc(d.site)}</span>${pos.name ? `<span class="tag t-blue">${esc(pos.name)} · 区间 ${pct(pos.lo, 0)}–${pct(pos.hi, 0)}</span>` : ''}
      ${m.margin != null && pos.lo != null && m.margin < pos.lo ? '<span class="tag t-risk">广告后低于区间</span>' : ''}<div class="sp"></div><span class="note">${Object.entries(P).filter(([, v]) => v).map(([k, v]) => esc(k) + ' ' + esc(v)).join(' · ')}</span></div>
    <div class="grid4" style="margin-top:12px;grid-template-columns:repeat(6,minmax(0,1fr))">
      <div class="card kpi"><div class="l">销售额（${d.from.slice(5)}~${d.to.slice(5)}）</div><div class="v">${usd(m.sales)}</div><div class="n">销量 ${num(m.units)}</div></div>
      <div class="card kpi"><div class="l">广告后利润率</div><div class="v ${cls(m.margin, pos.lo)}">${pct(m.margin)}</div><div class="n">广告前 ${pct(m.margin_pre)}</div></div>
      <div class="card kpi"><div class="l">TACOS</div><div class="v">${pct(m.tacos)}</div><div class="n">广告费 ${usd(m.ad)}</div></div>
      <div class="card kpi"><div class="l">回款率</div><div class="v">${pct(m.collect_rate)}</div><div class="n">回款 ${usd(m.collect)}</div></div>
      <div class="card kpi"><div class="l">可用天数</div><div class="v ${inv.cover > 120 ? 'neg' : ''}">${inv.cover ?? '—'}</div><div class="n">可售 ${num(inv.sell)} · 国内 ${num(inv.home)}</div></div>
      <div class="card kpi"><div class="l">近 3 月广告后</div><div class="v" style="font-size:14px;line-height:1.7">${d.months.map((x) => `${x.month.slice(5)}月 <span class="${cls(x.margin, pos.lo)}">${pct(x.margin)}</span>`).join('<br>') || '—'}</div></div></div>
    <div class="row" style="margin-top:12px;align-items:flex-start">
      <section class="card" style="flex:3 1 520px"><div class="row"><h2>款式 · 销售额占比 vs 广告费占比</h2><span class="note">广告按帖子SKU 最长匹配归到子SKU → 款式（${d.rust ? 'Rust 内核' : 'Python 算法'}）${d.unmatched_ad ? ' · 未匹配广告 ' + usd(d.unmatched_ad) : ''}</span></div>
        <table class="t" style="margin-top:6px"><thead><tr><th>款式</th><th class="r">销售额</th><th class="r">销量</th><th class="r">广告费</th><th style="width:38%">销售 / 广告占比</th></tr></thead><tbody>
        ${d.styles.map((s) => `<tr><td><b>${esc(s.style)}</b> ${s.lead ? '<span class="tag t-ad">引流款</span>' : ''}${s.organic ? '<span class="tag t-ok">自然卖得好</span>' : ''}</td><td class="r">${usd(s.sales)}</td><td class="r">${num(s.units)}</td><td class="r">${usd(s.ad)}</td>
          <td><div class="bars"><div class="b" style="background:#0F766E;width:${Math.round(s.s_share * 100)}%"></div><div class="b" style="background:#F59E0B;height:5px;margin-top:3px;width:${Math.round(s.a_share * 100)}%"></div></div><span class="note">销售 ${pct(s.s_share, 0)} · 广告 ${pct(s.a_share, 0)}</span></td></tr>`).join('') || '<tr><td colspan="5" class="empty">没有数据</td></tr>'}</tbody></table>
        <div class="note" style="margin-top:6px">引流款按「自身 + 带动尺码」评估；「自然卖得好」= 销售占比 ≥ 12% 且广告占比 ≤ 3%，可以作为机遇。</div></section>
      <section class="card" style="flex:2 1 320px"><h2>未关闭风险机遇</h2>${d.risks.map((c) => `<div class="row" style="padding:6px 0;border-bottom:1px solid var(--line2);cursor:pointer" data-r="${c.id}">${sevTag(c.sev)}<b>${esc(c.kind_name)}</b><span class="note">${esc(c.obj)}</span><span class="sp"></span><span class="tag ${STC[c.status] || 't-mute'}">${esc(c.status_cn)}</span></div>`).join('') || '<div class="note" style="margin-top:6px">没有</div>'}
        <h2 style="margin-top:14px">退货原因</h2>${d.returns.map((r) => `<div class="row" style="justify-content:space-between;padding:3px 0"><span>${esc(r.reason)}</span><b>${num(r.n)}</b></div>`).join('') || '<div class="note">没有</div>'}
        <h2 style="margin-top:14px">企划定价方案</h2>${d.plans.map((p) => `<div class="note" style="padding:3px 0">#${p.id} · ${esc(p.status)} · 企划 ${esc(p.created_by || '')} · 审核 ${esc(p.reviewed_by || '—')} ${full(p.reviewed_at)}</div>`).join('') || '<div class="note">没有方案</div>'}</section></div>`;
  $('app').querySelectorAll('[data-r]').forEach((b) => (b.onclick = () => openRisk(b.dataset.r)));
};

/* ---------------- 定价 ---------------- */
ROUTES.pricing = async () => {
  const d = await api('pricing');
  const ST = { pack: ['包装确认', 't-ok'], plan: ['待企划定价', 't-warn'], rev: ['待经理审核', 't-blue'], live: ['已生效', 't-ok'], dev: ['定位复核', 't-risk'] };
  const N = ['包装确认', '企划方案', '经理审核', '店长执行', '监控 · 复核'], IX = { pack: 0, plan: 1, rev: 2, live: 4, dev: 4 };
  $('app').innerHTML = `<div class="row"><h1>定价</h1><span class="note">包装确认 → 企划方案 → 经理审核 → 店长执行 → 监控与定位复核 · 利润率按广告后（${d.from} ~ ${d.to}）</span></div>
    <div class="grid4" style="margin-top:12px;grid-template-columns:repeat(5,minmax(0,1fr))">${Object.entries(ST).map(([k, v]) => `<div class="card kpi"><div class="l">${v[0]}</div><div class="v ${k === 'dev' ? 'neg' : ''}">${d.rows.filter((r) => r.stage === k).length}</div></div>`).join('')}</div>
    <div class="card" style="margin-top:12px;overflow-x:auto"><table class="t"><thead><tr><th>站点 · 父SKU</th><th>定位</th><th style="width:34%">进度</th><th class="r">广告后利润率</th><th class="r">可用天数</th><th>方案</th><th></th></tr></thead><tbody>
    ${d.rows.map((r) => { const cur = IX[r.stage]; return `<tr class="click" data-s="${esc(r.site)}" data-p="${esc(r.parent)}"><td><b class="mono">${esc(r.parent)}</b><div class="note">${esc(r.site)}</div></td><td>${r.pos ? esc(r.pos) + '<div class="note">' + pct(r.lo, 0) + '–' + pct(r.hi, 0) + '</div>' : '<span class="note">未设定</span>'}</td>
      <td><div style="display:flex;gap:4px">${N.map((n, j) => `<div style="flex:1"><div style="height:6px;border-radius:3px;background:${j < cur || (r.stage === 'live' && j === cur) ? '#0F766E' : j === cur ? (r.stage === 'dev' ? '#DC2626' : '#F59E0B') : '#E2E8F0'}"></div><div class="note" style="font-size:11px;${j === cur ? 'color:var(--ink);font-weight:700' : ''}">${n}</div></div>`).join('')}</div></td>
      <td class="r ${cls(r.margin, r.lo)}">${pct(r.margin)}</td><td class="r ${r.cover > 120 ? 'neg' : ''}">${r.cover ?? '—'}</td>
      <td class="note">${r.plan ? '#' + r.plan.id + ' ' + esc(r.plan.status) + ' · ' + esc(r.plan.created_by || '') : '无'}${r.pack_open ? ' · 包装待处理 ' + r.pack_open : ''}</td><td><span class="tag ${ST[r.stage][1]}">${ST[r.stage][0]}</span></td></tr>`; }).join('') || '<tr><td colspan="7" class="empty">没有数据</td></tr>'}</tbody></table>
    <div class="note" style="margin-top:8px">定位复核：广告后利润率低于定位下限且可用天数 > 120 天，建议企划评估是否转清仓款（下限 −20%）或写原因维持。</div></div>`;
  $('app').querySelectorAll('tr[data-p]').forEach((tr) => (tr.onclick = () => { location.hash = '#/sku/' + encodeURIComponent(tr.dataset.s) + '/' + encodeURIComponent(tr.dataset.p); }));
};

/* ---------------- 计划 ---------------- */
ROUTES.plan = async (rest) => {
  const d = await api('plan' + (rest[0] ? '?month=' + rest[0] : ''));
  const SB = { pending_mgr: ['待经理审核', 't-warn'], approved: ['已通过', 't-ok'], rejected: ['已驳回', 't-risk'], draft: ['草稿', 't-blue'], submitted: ['待店长审核', 't-warn'], new: ['未制定', 't-mute'], 未制定: ['未制定', 't-mute'] };
  const tg = (s) => { const v = SB[s] || [s || '—', 't-mute']; return `<span class="tag ${v[1]}">${esc(v[0])}</span>`; };
  $('app').innerHTML = `<div class="row"><h1>计划与绩效 · ${esc(d.month)}</h1><span class="note">父SKU 目标（t_wb_sales_target，经理审核）与子SKU 计划（t_wb_sales_plan，店长审核）合在一张表</span><div class="sp"></div><input id="pm" type="month" value="${esc(d.month)}" style="height:32px;border:1px solid var(--line);border-radius:8px;padding:0 8px"></div>
    <div class="card" style="margin-top:12px;overflow-x:auto"><table class="t"><thead><tr><th>站点 · 父SKU</th><th>运营</th><th class="r">目标销量</th><th class="r">目标销售额</th><th class="r">目标利润率</th><th class="r">近 90 天广告后</th><th>定位区间</th><th>目标（经理）</th><th>子SKU 计划（店长）</th></tr></thead><tbody>
    ${d.rows.map((r) => `<tr><td><b class="mono">${esc(r.parent)}</b><div class="note">${esc(r.site)}</div></td><td>${esc(r.operator || '')}</td><td class="r">${num(r.units)}</td><td class="r">${usd(r.sales)}</td>
      <td class="r ${r.margin != null && r.lo != null && r.margin < r.lo ? 'neg' : ''}">${pct(r.margin)}</td><td class="r ${cls(r.hist, r.lo)}">${pct(r.hist)}</td><td>${r.pos ? esc(r.pos) + ' ' + pct(r.lo, 0) + '–' + pct(r.hi, 0) : '—'}</td>
      <td>${tg(r.status)}${r.review_note ? '<div class="note">' + esc(r.review_note) + '</div>' : ''}</td><td>${tg(r.plan_status)}</td></tr>`).join('') || '<tr><td colspan="9" class="empty">这个月还没有目标</td></tr>'}</tbody></table>
    <div class="note" style="margin-top:8px">目标利润率低于定位下限的标红；经理审核时建议同时发起定位复核。</div></div>`;
  $('pm').onchange = (e) => { location.hash = '#/plan/' + e.target.value; };
};

/* ---------------- 运行状态 ---------------- */
ROUTES.system = async () => {
  const d = await api('system');
  $('app').innerHTML = `<h1>运行状态</h1><div class="kv" style="margin-top:12px">${[['数据库', d.db === true ? '已连接' : '失败：' + d.db], ['数据日期', d.data_date], ['计算内核', d.rust.rust ? 'Rust · ' + d.rust.version : 'Python 回退算法（未编译 Rust 内核）'], ['端口', d.port], ['配置来源', d.config], ['负责范围（站点×父SKU）', d.pairs], ['写回模式', d.allow_write ? '开启：风险机遇操作写 t_ro_case' : '关闭（演示）：只记在 data/lv_patches.json'], ['演示改动条数', d.demo_patches], ['当前用户', d.user.name + ' · ' + d.user.role]].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${esc(v)}</div></div>`).join('')}</div>
    <div class="row" style="margin-top:12px"><button class="btn" id="rf">清除缓存并刷新</button></div>`;
  $('rf').onclick = async () => { await api('refresh', {}); toast('已刷新'); route(); };
};

$('q').onkeydown = async (e) => {
  if (e.key !== 'Enter') return;
  const v = e.target.value.trim().toUpperCase(); if (!v) return;
  try { const b = await api('board?days=90'); const hit = b.rows.find((r) => r.parent === v) || b.rows.find((r) => r.parent.includes(v)); if (hit) location.hash = '#/sku/' + encodeURIComponent(hit.site) + '/' + encodeURIComponent(hit.parent); else toast('没找到 ' + v + '（或不在你的负责范围）', 1); } catch (err) { toast(err.message, 1); }
};
$('logout').onclick = async () => { try { await api('logout', {}); } catch (e) { /* ignore */ } S.user = null; renderLogin(); };
boot();
