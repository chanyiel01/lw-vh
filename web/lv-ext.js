/* lewei-vh 前端扩展：加载在原系统 wb-core.js 之后。
   - 新增「我的工作台」(#/home) 与「风险机遇中心」(#/risk) 两个页面；
   - 风险机遇的所有处理动作，直接嵌入原系统的处理面板 MODS.ro（同一套业务逻辑和接口）；
   - 左侧导航：分组可折叠、快速查找。
   原系统所有页面、接口、权限判断保持不变。 */
(function () {
  'use strict';
  const E = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pct = (v, d = 1) => (v == null || isNaN(v) ? '—' : (v * 100).toFixed(d) + '%');
  const usd = (v) => (v == null ? '—' : '$' + Math.round(v).toLocaleString());
  const cls = (v, lo) => (v == null ? '' : v < 0 ? 'neg' : lo != null && v < lo ? 'wn' : 'pos');
  const full = (t) => (t ? String(t).replace('T', ' ').slice(0, 16) : '—');
  const say = (m, t) => { try { toast(m, t); } catch (e) { console.log(m); } };

  async function lv(path) {
    const r = await fetch('/api/lv/' + path);
    if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname + location.hash); throw new Error('请先登录'); }
    const d = await r.json().catch(() => ({ error: '服务返回异常' }));
    if (d.error) throw new Error(d.error);
    return d;
  }

  /* 风险机遇中心：按原系统「风险机遇（运营岗）」的权限显示 */
  if (typeof navOk === 'function') {
    const base = navOk;
    // eslint-disable-next-line no-global-assign
    navOk = function (k) { return k === 'risk' ? base('ro') : k === 'home' ? true : base(k); };
  }
  if (!location.hash || location.hash === '#' || location.hash === '#/') history.replaceState(null, '', '#/home');

  /* ================= 我的工作台 ================= */
  const H = { tab: 'todo' };
  const MC = { 风险机遇: 't-risk', 广告需求: 't-ad', 企划定价: 't-blue', 月度计划: 't-blue', 价格变动: 't-warn', 费用问题单: 't-warn', 包装: 't-ok', 市场信号: 't-ad' };
  ROUTES.home = async (app) => {
    app.innerHTML = '<div class="card pad"><div class="empty">载入我的待办…</div></div>';
    let d;
    try { d = await lv('home'); } catch (e) { app.innerHTML = `<div class="card pad"><div class="empty">${E(e.message)}</div></div>`; return; }
    const t = d.total || {};
    const tabs = [['todo', '待我处理'], ['review', '待我审核'], ['flow', '我发起 · 流转中']];
    const cnt = (k) => d.items.filter((x) => x.tab === k).length;
    const render = () => {
      const list = d.items.filter((x) => x.tab === H.tab);
      app.innerHTML = `<div class="lv">
      <div class="row" style="align-items:flex-end"><div><h1>${E(d.user)} · 我的工作台</h1><div class="note" style="margin-top:4px">把各模块里需要你动手的事汇总到一处，点一条直接进入原模块处理 · 指标区间 ${E(d.from)} ~ ${E(d.to)}（近 30 天，负责范围内）</div></div><div class="sp"></div>
        <span class="tag t-risk">逾期 ${d.items.filter((x) => x.late).length}</span><span class="tag t-mute">共 ${d.items.length} 条</span></div>
      <div class="grid4">
        ${'margin' in t ? `<div class="card kpi"><div class="l">广告后利润率</div><div class="v ${cls(t.margin)}">${pct(t.margin)}</div><div class="n">${d.rows} 个父SKU · 销售额 ${usd(t.sales)}</div></div>` : `<div class="card kpi"><div class="l">销售额</div><div class="v">${usd(t.sales)}</div><div class="n">${d.rows} 个父SKU · 销量 ${Math.round(t.units || 0).toLocaleString()}</div></div>`}
        <div class="card kpi"><div class="l">TACOS</div><div class="v">${pct(t.tacos)}</div><div class="n">广告费 ${usd(t.ad)}</div></div>
        <div class="card kpi"><div class="l">回款率</div><div class="v">${pct(t.collect_rate)}</div><div class="n">回款 ${usd(t.collect)}</div></div>
        ${'margin' in t ? `<div class="card kpi"><div class="l">低于定位区间 / 需定位复核</div><div class="v ${t.below ? 'neg' : ''}">${t.below || 0} / ${t.review || 0}</div><div class="n">按广告后利润率 · <a href="#/board">销售看板 →</a></div></div>` : `<div class="card kpi"><div class="l">待我处理 / 审核</div><div class="v">${cnt('todo')} / ${cnt('review')}</div><div class="n"><a href="#/board">销售看板 →</a></div></div>`}
      </div>
      <div class="card" style="border-style:dashed;display:flex;gap:10px;align-items:center;flex-wrap:wrap"><b>系统已自动处理，不打扰你</b><span class="note">近 30 天：风险点指标恢复自动关闭 ${d.auto.ro_auto} · 包装任务系统核对自动关闭 ${d.auto.pack_auto}</span><div class="sp"></div><a href="#/review" class="note">审核中心 →</a><a href="#/mg" class="note">管控中心 →</a></div>
      <div class="card inbox">
        <div class="row" style="padding:10px 14px;border-bottom:1px solid var(--line2)"><div class="lseg">${tabs.map(([k, n]) => `<button data-t="${k}" class="${k === H.tab ? 'on' : ''}">${n} <b>${cnt(k)}</b></button>`).join('')}</div><div class="sp"></div><span class="note">按 严重度 × 次数 × 等待时长 排序</span></div>
        ${list.map((x) => `<div class="it" data-l="${E(x.link)}"><span class="bar" style="background:${x.late ? '#DC2626' : x.age > 24 ? '#F59E0B' : '#E2E8F0'}"></span>
          <div style="flex:1;min-width:0"><div class="row" style="gap:6px"><span class="tag ${MC[x.mod] || 't-mute'}">${E(x.mod)}</span><b>${E(x.title)}</b></div><div class="note" style="margin-top:3px">${E(x.sub)}</div></div>
          <span class="note" style="white-space:nowrap;${x.late ? 'color:var(--risk);font-weight:700' : ''}">${x.age ? (x.age > 48 ? Math.round(x.age / 24) + ' 天' : Math.round(x.age) + ' 小时') : ''}</span></div>`).join('') || '<div class="empty">这一栏没有事项</div>'}
      </div></div>`;
      app.querySelectorAll('[data-t]').forEach((b) => (b.onclick = () => { H.tab = b.dataset.t; render(); }));
      app.querySelectorAll('[data-l]').forEach((b) => (b.onclick = () => { location.hash = b.dataset.l; }));
    };
    render();
  };

  /* ================= 风险机遇中心 ================= */
  const SEV = { critical: ['严重', '#FDE2E2', '#B42318'], heavy: ['较重', '#FEF0E1', '#B54708'], normal: ['一般', '#FEF7C3', '#854A0E'], minor: ['轻微', '#F2F4F7', '#475467'], opp: ['机遇', '#DCFCE7', '#166534'] };
  const STC = { open: 't-warn', pending: 't-warn', ignore_pending: 't-warn', approved: 't-blue', queued: 't-blue', matched: 't-ok', executing: 't-ok', adreq: 't-ad', rejected: 't-risk', closed: 't-mute', ignored: 't-mute' };
  const sevTag = (s) => { const v = SEV[s] || SEV.normal; return `<span class="tag" style="background:${v[1]};color:${v[2]}">${v[0]}</span>`; };
  const F = { parent: '', typ: '', mine: false };
  ROUTES.risk = async (app, rest) => {
    app.innerHTML = '<div class="card pad"><div class="empty">载入风险机遇…</div></div>';
    let d;
    try { d = await lv('risk'); } catch (e) { app.innerHTML = `<div class="card pad"><div class="empty">${E(e.message)}</div></div>`; return; }
    const all = d.cases;
    const COLS = [['待制定措施', 'open · rejected', ['open', 'rejected']], ['待店长审核', 'pending · ignore_pending', ['pending', 'ignore_pending']], ['价格队列', 'approved · queued', ['approved', 'queued']], ['执行中 · 待关闭', 'executing · matched · adreq', ['executing', 'matched', 'adreq']], ['已关闭 / 已忽略（近 14 天）', 'closed · ignored', ['closed', 'ignored']]];
    const render = () => {
      const parents = [...new Set(all.map((c) => c.parentsku))].sort();
      const fit = all.filter((c) => (!F.parent || c.parentsku === F.parent) && (!F.typ || c.typ === F.typ) && (!F.mine || c.mine));
      app.innerHTML = `<div class="lv">
      <div class="row"><h1>风险机遇中心</h1><span class="note">t_ro_case / t_ro_issue · ${all.length} 条 · 点卡片看全部详情；「处理」用的是原系统同一套流程</span><div class="sp"></div><a class="btn sm" href="#/ro">原「风险机遇（运营岗）」列表</a><a class="btn sm" href="#/mro">风险机遇（企划岗）</a></div>
      <div class="row"><span class="note">父SKU</span><div class="lseg">${[''].concat(parents).map((p) => `<button data-p="${E(p)}" class="${p === F.parent ? 'on' : ''}">${E(p || '全部')} <span class="note">${all.filter((c) => !p || c.parentsku === p).length}</span></button>`).join('')}</div>
        <span class="note">类型</span><div class="lseg">${[['', '全部'], ['risk', '风险'], ['opp', '机遇'], ['adj', '调价']].map(([k, n]) => `<button data-ty="${k}" class="${k === F.typ ? 'on' : ''}">${n}</button>`).join('')}</div>
        <div class="lseg"><button data-mine class="${F.mine ? 'on' : ''}">只看在我手里 ${all.filter((c) => c.mine).length}</button></div></div>
      <div style="overflow-x:auto"><div class="board5">${COLS.map(([n, sub, sts]) => { const cs = fit.filter((c) => sts.includes(c.status)); return `<section class="col"><div style="padding:2px 4px 8px"><b>${n}</b> <span class="note">${cs.length}</span><div class="note" style="font-size:11px">${sub}</div></div>
        ${cs.map((c) => `<button class="rc" data-id="${c.id}" style="border-left:3px solid ${(SEV[c.sev] || SEV.normal)[2]}"><div class="row" style="gap:4px">${sevTag(c.sev)}<span class="tag ${c.typ === 'opp' ? 't-ok' : 't-mute'}">${E(c.kind_name)}</span>${c.level > 1 ? `<b style="font-size:11px;color:var(--warn)">×${c.level}</b>` : ''}<span class="sp" style="flex:1"></span><span class="note">#${c.id}</span></div>
          <div class="mono" style="font-weight:700;margin-top:6px">${E(c.parentsku)}</div><div style="font-size:12px;color:var(--ink2)">${E(c.obj)}</div><div class="note" style="margin-top:4px;line-height:1.5">${E(c.brief)}</div>
          <div class="row" style="justify-content:space-between;margin-top:8px"><span class="tag ${STC[c.status] || 't-mute'}">${E(c.status_cn)}</span><span class="note">${E(c.hold)} · ${String(c.created_at || '').slice(5, 10)}</span></div></button>`).join('')}</section>`; }).join('')}</div></div></div>`;
      app.querySelectorAll('[data-p]').forEach((b) => (b.onclick = () => { F.parent = b.dataset.p; render(); }));
      app.querySelectorAll('[data-ty]').forEach((b) => (b.onclick = () => { F.typ = b.dataset.ty; render(); }));
      const m = app.querySelector('[data-mine]'); if (m) m.onclick = () => { F.mine = !F.mine; render(); };
      app.querySelectorAll('[data-id]').forEach((b) => (b.onclick = () => openRisk(b.dataset.id, 'info')));
    };
    render();
    if (rest && rest[0]) openRisk(rest[0], 'info');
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

  async function openRisk(id, tab) {
    let d;
    try { d = await lv('risk/detail?id=' + encodeURIComponent(id)); } catch (e) { say(e.message, 'err'); return; }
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
    const skuHref = '#/sku/' + encodeURIComponent(c.site) + '/' + encodeURIComponent(c.parentsku);
    const host = document.createElement('div');
    host.innerHTML = `<div class="lv-bg"></div><aside class="lv-d">
      <div class="hd"><div class="row"><span class="mono note">#${c.id}</span>${sevTag(c.sev)}<span class="tag ${c.typ === 'opp' ? 't-ok' : 't-mute'}">${E(c.kind_name)}</span><span class="tag ${STC[c.status] || 't-mute'}">${E(c.status_cn)}</span>${c.level > 1 ? `<b style="color:var(--warn);font-size:12px">再次预警 ×${c.level}</b>` : ''}<span class="sp"></span><a class="btn sm" href="${skuHref}" data-x>单品全貌 ↗</a><button class="btn sm" data-x>关闭 (ESC)</button></div>
        <h2 style="margin:8px 0 2px;font-size:18px"><span class="mono">${E(c.parentsku)}</span> · ${E(c.obj)}</h2>
        <div class="note">${E(c.site)} · 创建 ${full(c.created_at)} · 更新 ${full(c.updated_at)} · 当前在 <b>${E(c.hold)}</b> 手里</div>
        <div class="tabs2"><button data-tab="info">全部详情</button><button data-tab="act">处理（原系统流程）</button></div></div>
      <div class="bd" data-pane="info">
        <section class="card"><div class="row"><b>诊断指标</b><span class="note">t_ro_issue.metrics · ${c.issues.length} 条问题</span></div>
          <div class="kv" style="margin-top:8px">${metrics.map(([k, v, bad]) => `<div><div class="k">${E(k)}</div><div class="v" style="${bad ? 'color:var(--risk)' : ''}">${E(v)}</div></div>`).join('') || '<div class="note">无指标</div>'}</div>
          ${kids.length ? `<div style="margin-top:10px"><div class="note">各子SKU（颜色）价格</div>${kids.map((x) => `<div class="row" style="gap:8px;padding:2px 0"><span class="mono" style="width:150px;font-size:12px">${E(x[0])}</span><span style="display:inline-block;height:8px;border-radius:4px;background:#99F6E4;width:${Math.round(x[1] / mx * 240)}px"></span><span>$${E(x[1])}</span></div>`).join('')}</div>` : ''}
          <div style="margin-top:10px;border-top:1px dashed var(--line);padding-top:6px">${c.issues.map((i) => `<div class="note">问题 #${i.id} · ${E(i.typ)} · 第 ${E(i.n)} 次 · ${i.status === 'open' ? '未关闭' : '已关闭'} · 首次 ${E(i.first_at)} · 最近 ${E(i.last_at)}${i.cooldown_until ? ' · 冷却至 ' + E(i.cooldown_until) : ''}</div>`).join('')}</div></section>
        <section class="card"><div class="row"><b>销售策略 / 处理方案</b><span class="note">t_ro_case.plan</span></div>
          ${pk.length ? `<div style="overflow-x:auto"><table class="t" style="margin-top:6px"><thead><tr><th>子SKU</th><th>新售价</th><th>促销 %</th><th>促销期</th><th>TACOS %</th><th>广告 $/天</th><th>说明</th></tr></thead><tbody>${pk.map(([k, x]) => `<tr><td class="mono">${E(k)}</td><td><b>${x.new_price ? '$' + E(x.new_price) : '—'}</b></td><td>${E(x.promo ?? '—')}</td><td>${x.promo_from ? E(x.promo_from) + ' ~ ' + E(x.promo_to) : '—'}</td><td>${E(x.tacos ?? '—')}</td><td>${E(x.ad_daily ?? '—')}</td><td>${E(x.note || '')}</td></tr>`).join('')}</tbody></table></div>
            <div class="note" style="margin-top:6px">执行期 ${E(pl.exec_from || '—')} ~ ${E(pl.exec_to || '—')} · 跳过价格队列 ${pl.skip_price_queue === true ? '是' : pl.skip_price_queue === false ? '否' : '—'} · 结论 ${E({ resolved: '已解决', data_abnormal: '数据异常' }[pl.resolve_kind] || pl.resolve_kind || '—')} · ${E(pl.note || '')}</div>` : `<div class="note" style="margin-top:6px">还没有方案。${pl ? E(JSON.stringify(pl)) : ''}</div>`}</section>
        <section class="card"><b>审核 · 忽略 · 关闭 · 价格队列</b><div class="kv" style="grid-template-columns:repeat(2,minmax(0,1fr));margin-top:8px">${flow.map(([k, v]) => `<div><div class="k">${k}</div><div class="v" style="font-weight:600">${E(v == null || v === '' ? '—' : v)}</div></div>`).join('')}</div></section>
        <section class="card"><b>执行与效果评估</b><div class="note" style="margin-top:6px;line-height:1.8">执行期 ${E(c.exec_from || '—')} ~ ${E(c.exec_to || '—')} · 评估时间 ${full(c.eval_at)}<br>${res ? `对比基期 ${E((res.base || []).join(' ~ '))} · 数据截至 ${E(res.as_of || '—')} · ${res.final ? '已定稿' : res.pending ? '等待数据' : '评估中'}${res.score != null ? ' · 得分 ' + E(res.score) + ' ' + E(res.grade || '') : ''}<br>${E(res.note || '')}` : '执行结束后系统按利润快照自动评分'}</div></section>
        <section class="card"><div class="row"><b>留痕</b><span class="note">t_ro_case.log · ${logs.length} 条</span></div><div class="log" style="margin-top:8px">${logs.map((l) => `<div><div class="note"><span class="mono">${E(l.at)}</span> · <b style="color:${l.by === '系统' ? '#475569' : 'var(--ok)'}">${E(l.by)}</b></div><div>${E(l.act)}</div>${l.note ? `<div class="note" style="background:#F1F5F9;border-radius:6px;padding:4px 8px;margin-top:3px">${E(l.note)}</div>` : ''}</div>`).join('') || '<div class="note">没有留痕</div>'}</div></section>
        <section class="card"><b>同父SKU 关联信息</b>
          <div class="kv" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-top:8px">${[['定位区间', R.pos ? R.pos + ' ' + pct(R.lo, 0) + '–' + pct(R.hi, 0) : '未设定'], ['近 90 天广告后利润率', pct(R.margin90)], ['TACOS', pct(R.tacos90)], ['可用天数', R.cover ?? '—'], ['企划定价方案', R.plc || '无'], ['未关闭风险机遇', R.ro_open + ' / 共 ' + R.ro_total], ['费用问题单未解决', R.fee_open], ['包装任务未关闭', R.pack_open], ['价格变动未核对', R.lp_open], ['广告需求（执行 / 总）', R.adreq_done + ' / ' + R.adreq]].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${E(v)}</div></div>`).join('')}</div>
          <div class="note" style="margin-top:8px">${Object.entries(P).filter(([, v]) => v).map(([k, v]) => E(k) + '：' + E(v)).join(' · ')}</div>
          ${(R.mg || []).map((x) => `<div class="note">· 管控预警：${E(x)}</div>`).join('')}</section>
        <section class="card"><details><summary style="cursor:pointer;font-weight:700">全部字段（t_ro_case 原始值）</summary><div class="mono" style="font-size:11.5px;margin-top:8px">${raw.map((k) => `<div style="display:grid;grid-template-columns:140px 1fr;gap:8px;padding:3px 0;border-bottom:1px solid var(--line2)"><span class="note">${E(k)}</span><span style="word-break:break-all">${E(c[k] == null ? 'NULL' : typeof c[k] === 'object' ? JSON.stringify(c[k]) : c[k])}</span></div>`).join('')}</div></details></section>
      </div>
      <div class="bd" data-pane="act" style="display:none"><div id="lv-ro-act"></div></div></aside>`;
    document.body.appendChild(host);
    const onEsc = (ev) => { if (ev.key === 'Escape') close(); };
    const close = () => { document.removeEventListener('keydown', onEsc); host.remove(); };
    document.addEventListener('keydown', onEsc);
    host.querySelector('.lv-bg').onclick = close;
    host.querySelectorAll('[data-x]').forEach((b) => (b.onclick = close));
    let mounted = false;
    const show = (k) => {
      host.querySelectorAll('[data-tab]').forEach((b) => b.classList.toggle('on', b.dataset.tab === k));
      host.querySelectorAll('[data-pane]').forEach((p) => (p.style.display = p.dataset.pane === k ? '' : 'none'));
      if (k === 'act' && !mounted) {
        mounted = true;
        const el = host.querySelector('#lv-ro-act');
        if (typeof MODS === 'undefined' || !MODS.ro) { el.innerHTML = `<div class="card">原系统处理面板未加载，请到 <a href="#/ro">风险机遇（运营岗）</a> 处理。</div>`; return; }
        MODS.ro(el, { site: c.site, parent: c.parentsku, id: c.id, modal: true, onDone: () => { close(); say('已提交'); if (location.hash.startsWith('#/risk')) ROUTES.risk(document.getElementById('app'), []); if (typeof refreshNavBadges === 'function') refreshNavBadges(true); } });
      }
    };
    host.querySelectorAll('[data-tab]').forEach((b) => (b.onclick = () => show(b.dataset.tab)));
    show(tab || 'info');
  }
  window.lvOpenRisk = openRisk;

  /* ================= 左侧导航：折叠 + 查找 ================= */
  function sideEnhance() {
    const nav = document.getElementById('tabs');
    if (!nav || nav.dataset.lv) return;
    nav.dataset.lv = '1';
    let fold = {};
    try { fold = JSON.parse(localStorage.getItem('lv-fold') || '{}'); } catch (e) { fold = {}; }
    const groups = [...nav.querySelectorAll('.side-g')];
    const items = (g) => { const out = []; let n = g.nextElementSibling; while (n && !n.classList.contains('side-g')) { if (n.tagName === 'A') out.push(n); n = n.nextElementSibling; } return out; };
    const apply = () => groups.forEach((g) => { const f = !!fold[g.textContent]; g.classList.toggle('lv-fold', f); items(g).forEach((a) => a.classList.toggle('lv-hide', f && !a.classList.contains('on'))); });
    groups.forEach((g) => (g.onclick = () => { fold[g.textContent] = !fold[g.textContent]; try { localStorage.setItem('lv-fold', JSON.stringify(fold)); } catch (e) { /* ignore */ } apply(); }));
    const box = document.createElement('div');
    box.className = 'lv-find';
    box.innerHTML = '<input placeholder="找功能…（如 定价、广告、库存）">';
    nav.parentNode.insertBefore(box, nav);
    const inp = box.querySelector('input');
    inp.oninput = () => {
      const v = inp.value.trim();
      if (!v) { apply(); groups.forEach((g) => (g.style.opacity = '')); return; }
      groups.forEach((g) => { const hit = items(g).filter((a) => a.textContent.includes(v)); items(g).forEach((a) => a.classList.toggle('lv-hide', !a.textContent.includes(v))); g.style.opacity = hit.length ? '' : '.35'; });
    };
    inp.onkeydown = (e) => { if (e.key === 'Enter') { const a = [...nav.querySelectorAll('a[data-k]')].find((x) => !x.classList.contains('lv-hide') && x.style.display !== 'none'); if (a) { location.hash = a.getAttribute('href'); inp.value = ''; inp.oninput(); } } };
    apply();
    window.addEventListener('hashchange', () => setTimeout(apply, 0));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', sideEnhance); else sideEnhance();
}());
