//! lewei-vh 计算内核（常驻进程，标准输入 / 输出逐行协议，零第三方依赖）。
//!
//! 协议：每个请求 = 头行 `CMD<TAB>参数行数`，随后若干数据行；回应若干行，最后一行 `END`。
//! 字段之间用 TAB 分隔，字段里的 TAB / 换行由调用方替换掉。
//!
//! 命令：
//!   PING 0                          → `PONG <版本>`
//!   MATCH n   第 1 行：子SKU 列表（TAB 分隔）；其后 n-1 行：每行一个帖子SKU
//!             → 每行输出命中的子SKU 下标（最长子串命中；未命中 -1）。用 Aho-Corasick 自动机，O(总长度)。
//!   AGG n     每行：key<TAB>v1<TAB>v2…（数值）→ 每个 key 一行：key<TAB>sum1<TAB>sum2…<TAB>行数（按首次出现顺序）
//!   RANK n    每行：id<TAB>严重度权重<TAB>次数<TAB>已等小时<TAB>影响金额 → 按综合分降序输出 id<TAB>分数
//!   QUIT 0    退出
use std::collections::{HashMap, VecDeque};
use std::io::{self, BufRead, BufWriter, Write};

const VERSION: &str = "lewei_core 0.1.0";

/// Aho-Corasick 自动机：对一组模式串（子SKU，大写）构建，查询文本中出现的最长模式。
struct Ac {
    goto_: Vec<HashMap<u8, usize>>,
    fail: Vec<usize>,
    /// 每个状态能识别的最长模式（含 fail 链继承）：(长度, 模式下标)
    best: Vec<Option<(usize, usize)>>,
}

impl Ac {
    fn new(pats: &[Vec<u8>]) -> Ac {
        let mut goto_: Vec<HashMap<u8, usize>> = vec![HashMap::new()];
        let mut best: Vec<Option<(usize, usize)>> = vec![None];
        for (pi, p) in pats.iter().enumerate() {
            if p.is_empty() {
                continue;
            }
            let mut s = 0usize;
            for &c in p {
                let nx = match goto_[s].get(&c) {
                    Some(&t) => t,
                    None => {
                        goto_.push(HashMap::new());
                        best.push(None);
                        let t = goto_.len() - 1;
                        goto_[s].insert(c, t);
                        t
                    }
                };
                s = nx;
            }
            let cand = (p.len(), pi);
            best[s] = Some(match best[s] {
                Some(b) if b.0 >= cand.0 => b,
                _ => cand,
            });
        }
        let n = goto_.len();
        let mut fail = vec![0usize; n];
        let mut q = VecDeque::new();
        let firsts: Vec<usize> = goto_[0].values().cloned().collect();
        for t in firsts {
            fail[t] = 0;
            q.push_back(t);
        }
        while let Some(r) = q.pop_front() {
            let edges: Vec<(u8, usize)> = goto_[r].iter().map(|(&c, &t)| (c, t)).collect();
            for (c, u) in edges {
                q.push_back(u);
                let mut f = fail[r];
                loop {
                    if let Some(&t) = goto_[f].get(&c) {
                        if t != u {
                            fail[u] = t;
                            break;
                        }
                    }
                    if f == 0 {
                        fail[u] = 0;
                        break;
                    }
                    f = fail[f];
                }
                // 继承 fail 状态的最长模式
                if let Some(fb) = best[fail[u]] {
                    best[u] = Some(match best[u] {
                        Some(b) if b.0 >= fb.0 => b,
                        _ => fb,
                    });
                }
            }
        }
        Ac { goto_, fail, best }
    }

    fn longest(&self, text: &[u8]) -> Option<usize> {
        let mut s = 0usize;
        let mut hit: Option<(usize, usize)> = None;
        for &c in text {
            loop {
                if let Some(&t) = self.goto_[s].get(&c) {
                    s = t;
                    break;
                }
                if s == 0 {
                    break;
                }
                s = self.fail[s];
            }
            if let Some(b) = self.best[s] {
                // 最长优先；等长取先出现的模式下标较小者，保持稳定
                hit = Some(match hit {
                    Some(h) if h.0 > b.0 || (h.0 == b.0 && h.1 <= b.1) => h,
                    _ => b,
                });
            }
        }
        hit.map(|h| h.1)
    }
}

fn upper(s: &str) -> Vec<u8> {
    s.trim().bytes().map(|b| b.to_ascii_uppercase()).collect()
}

fn num(s: &str) -> f64 {
    s.trim().parse::<f64>().unwrap_or(0.0)
}

fn fmt(v: f64) -> String {
    if v == v.trunc() && v.abs() < 1e15 {
        format!("{}", v as i64)
    } else {
        let s = format!("{:.6}", v);
        s.trim_end_matches('0').trim_end_matches('.').to_string()
    }
}

fn main() {
    let stdin = io::stdin();
    let mut lines = stdin.lock().lines();
    let out = io::stdout();
    let mut w = BufWriter::new(out.lock());
    while let Some(Ok(head)) = lines.next() {
        let mut it = head.splitn(2, '\t');
        let cmd = it.next().unwrap_or("").trim().to_ascii_uppercase();
        let n: usize = it.next().unwrap_or("0").trim().parse().unwrap_or(0);
        let mut body: Vec<String> = Vec::with_capacity(n);
        for _ in 0..n {
            match lines.next() {
                Some(Ok(l)) => body.push(l),
                _ => break,
            }
        }
        match cmd.as_str() {
            "PING" => {
                let _ = writeln!(w, "PONG\t{}", VERSION);
            }
            "MATCH" => {
                if !body.is_empty() {
                    let pats: Vec<Vec<u8>> = body[0].split('\t').map(upper).collect();
                    let ac = Ac::new(&pats);
                    for t in &body[1..] {
                        match ac.longest(&upper(t)) {
                            Some(i) => {
                                let _ = writeln!(w, "{}", i);
                            }
                            None => {
                                let _ = writeln!(w, "-1");
                            }
                        }
                    }
                }
            }
            "AGG" => {
                let mut order: Vec<String> = Vec::new();
                let mut acc: HashMap<String, (Vec<f64>, u64)> = HashMap::new();
                for l in &body {
                    let mut f = l.split('\t');
                    let k = f.next().unwrap_or("").to_string();
                    let vals: Vec<f64> = f.map(num).collect();
                    let e = acc.entry(k.clone()).or_insert_with(|| {
                        order.push(k.clone());
                        (vec![0.0; vals.len()], 0)
                    });
                    if e.0.len() < vals.len() {
                        e.0.resize(vals.len(), 0.0);
                    }
                    for (i, v) in vals.iter().enumerate() {
                        e.0[i] += v;
                    }
                    e.1 += 1;
                }
                for k in &order {
                    let (v, c) = &acc[k];
                    let parts: Vec<String> = v.iter().map(|x| fmt(*x)).collect();
                    let _ = writeln!(w, "{}\t{}\t{}", k, parts.join("\t"), c);
                }
            }
            "RANK" => {
                let mut rows: Vec<(String, f64)> = body
                    .iter()
                    .map(|l| {
                        let f: Vec<&str> = l.split('\t').collect();
                        let g = |i: usize| f.get(i).map(|s| num(s)).unwrap_or(0.0);
                        // 综合分 = 严重度 × (1 + 0.25×(次数-1)) × (1 + 已等天数/3 封顶 3) + 影响金额的对数项
                        let sev = g(1);
                        let lvl = g(2).max(1.0);
                        let wait_d = (g(3) / 24.0).min(9.0);
                        let imp = g(4).abs();
                        let score = sev * (1.0 + 0.25 * (lvl - 1.0)) * (1.0 + wait_d / 3.0) + (1.0 + imp).ln();
                        (f.first().unwrap_or(&"").to_string(), score)
                    })
                    .collect();
                rows.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
                for (id, s) in rows {
                    let _ = writeln!(w, "{}\t{}", id, fmt((s * 1000.0).round() / 1000.0));
                }
            }
            "QUIT" => {
                let _ = writeln!(w, "END");
                let _ = w.flush();
                return;
            }
            _ => {
                let _ = writeln!(w, "ERR\tunknown command {}", cmd);
            }
        }
        let _ = writeln!(w, "END");
        let _ = w.flush();
    }
}
