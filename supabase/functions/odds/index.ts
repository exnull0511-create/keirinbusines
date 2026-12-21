/**
 * 最新オッズの取り直し窓口（Supabase Edge Function「odds」）。
 * 予想アシスト（docs/assist.html）の「最新オッズで取り直す」ボタンが呼ぶ。
 * 使い方: GET https://<project>.supabase.co/functions/v1/odds?url=https://keirin.kdreams.jp/<場>/racedetail/<race_id>/
 * 返すもの: {"n": 車数, "v": [3連単オッズ（車番の順列順 permutations(1..n,3)、欠場などは null）], "at": "HH:MM:SS"（日本時間の取得時刻）, "votes": 3連単の発売票数}
 * Kドリームスのレース詳細ページだけを読む（ほかのURLは断る）。同じページは20秒間は前回の結果を返す（相手に負荷をかけない）。
 * 解析は collector/kdreams.py の _parse_odds（3連単の部分）と同じやり方。
 * 反映: Supabase の MCP（deploy_edge_function、verify_jwt=false）で、このファイルを配置する。
 */
import { DOMParser, Element } from "jsr:@b-fuze/deno-dom";

const CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "apikey, authorization, content-type",
              "Access-Control-Allow-Methods": "GET, OPTIONS"};
const OK_URL = /^https:\/\/keirin\.kdreams\.jp\/[a-z0-9_-]+\/racedetail\/\d{16}\/?$/;
const CACHE = new Map<string, {t: number, body: string}>();

// 文字を全角→半角にそろえ、空白をまとめる（Python 版の norm と同じ）
const norm = (s: string | null) => (s ?? "").normalize("NFKC").replace(/\s+/g, " ").trim();
function num(s: string | null): number | null {
  const t = norm(s).replace(/,/g, "");
  if (/^-?\d+$/.test(t)) return parseInt(t, 10);
  if (/^-?\d*\.\d+$/.test(t)) return parseFloat(t);
  return null;
}
// 子要素の文字を空白でつないで取り出す（BeautifulSoup の get_text(" ") と同じ）
function text(el: Element): string {
  const out: string[] = [];
  const walk = (n: any) => { for (const c of n.childNodes) { if (c.nodeType === 3) out.push(c.textContent); else walk(c); } };
  walk(el);
  return out.join(" ");
}
const isInt = (x: number | null) => x !== null && Number.isInteger(x);

function parse3t(html: string) {
  const doc = new DOMParser().parseFromString(html, "text/html");
  const box = doc?.getElementById("JS_ODDSCONTENTS_3rentan");
  if (!box) return null;
  const o: Record<string, number> = {};
  for (const t of box.querySelectorAll("div.odds_table_wrapper table.odds_table") as Iterable<Element>) {
    const rows = [...t.querySelectorAll("tr")] as Element[];
    if (!rows.length) continue;
    const t0 = norm(text(rows[0]));
    const first = t0 ? num(t0.split(" ")[0]) : null;   // 表の1行目＝1着の車番
    let header: number[] | null = null;                 // 列見出し＝2着の車番
    for (const tr of rows.slice(1)) {
      const ths = [...tr.querySelectorAll("th")] as Element[];
      const tds = [...tr.querySelectorAll("td")] as Element[];
      const riderTd = tds.some(td => [...td.classList].some(c => c.includes("rider")));
      if (header === null && ths.length && !riderTd) {
        const hs = ths.map(th => num(text(th)));
        if (hs.filter(isInt).length >= 2) { header = hs.filter(isInt) as number[]; continue; }
      }
      if (header && ths.length && tds.length) {
        const third = num(text(ths[0]));                // 行見出し＝3着の車番
        header.forEach((second, k) => {
          if (k >= tds.length) return;
          const val = num(text(tds[k]));
          if (val !== null && first && third && second !== first && second !== third) o[`${first}-${second}-${third}`] = val;
        });
      }
    }
  }
  const ks = Object.keys(o);
  if (!ks.length) return null;
  const n = Math.max(...ks.flatMap(k => k.split("-").map(Number)));
  const v: (number | null)[] = [];
  for (let a = 1; a <= n; a++) for (let b = 1; b <= n; b++) for (let c = 1; c <= n; c++)
    if (a !== b && b !== c && a !== c) v.push(o[`${a}-${b}-${c}`] ?? null);
  const st = doc?.getElementById("JS_ODDSSTATUS_3rentan");
  const m = st ? norm(text(st)).match(/発売票数\s*([\d,]+)/) : null;
  return {n, v, votes: m ? parseInt(m[1].replace(/,/g, ""), 10) : null};
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", {headers: CORS});
  const url = new URL(req.url).searchParams.get("url") ?? "";
  const json = (body: string, status = 200) => new Response(body, {status, headers: {...CORS, "Content-Type": "application/json"}});
  if (!OK_URL.test(url)) return json(JSON.stringify({error: "Kドリームスのレース詳細ページのURLだけ受け付けます"}), 400);
  const hit = CACHE.get(url);
  if (hit && Date.now() - hit.t < 20000) return json(hit.body);
  try {
    const r = await fetch(url, {headers: {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept-Language": "ja,en;q=0.8"}});
    if (!r.ok) return json(JSON.stringify({error: `Kドリームスが応答しません（状態${r.status}）`}), 502);
    const p = parse3t(new TextDecoder("utf-8").decode(await r.arrayBuffer()));
    if (!p) return json(JSON.stringify({error: "3連単のオッズが見つかりません（発売前・発売終了の可能性）"}), 404);
    const at = new Date(Date.now() + 9 * 3600e3).toISOString().slice(11, 19);
    const body = JSON.stringify({...p, at});
    CACHE.set(url, {t: Date.now(), body});
    return json(body);
  } catch (e) {
    return json(JSON.stringify({error: "取得に失敗しました: " + String(e)}), 502);
  }
});
