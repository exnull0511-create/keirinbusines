/**
 * note の公開成績の窓口（Supabase Edge Function「note-results」）。公開ページ docs/note.html が呼ぶ。
 * 使い方: GET https://<project>.supabase.co/functions/v1/note-results
 * やること: 結果待ちのnoteに当たり外れと払戻を付けてから（keirin_note_open → keirin_note_settle）、公開してよい分だけを返す（keirin_note_public）。
 *   締切前の買い目、読みの種類、理由、AIの数字は返さない（データベース側で外している）。
 * 結果のもと: data ブランチの live/日付-results.json（レース後すぐ）→ 無ければ races/年/日付.jsonl.gz（翌朝の収集）。
 * 払戻は確定した3連単の払戻金×1点の金額。同着で当たり目が2つあるときは両方を見る。
 * 結果が見つからないものは「結果待ち」のままにする。30秒間は前回の答えを返す。
 * 反映: Supabase の MCP（deploy_edge_function、verify_jwt=false。だれでも読めるページのため）で、このファイルを配置する。
 */
const CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "apikey, authorization, content-type",
              "Access-Control-Allow-Methods": "GET, OPTIONS"};
const RAW = "https://raw.githubusercontent.com/exnull0511-create/keirinbusines/data/";
const URL_ = Deno.env.get("SUPABASE_URL")!, KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
let cache: {t: number, body: string} | null = null;

async function rpc(fn: string, body: unknown = {}) {
  const r = await fetch(`${URL_}/rest/v1/rpc/${fn}`, {method: "POST", body: JSON.stringify(body),
    headers: {apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json"}});
  if (!r.ok) throw new Error(`${fn} 状態${r.status}`);
  const t = await r.text();
  return t ? JSON.parse(t) : null;
}
type Refund = {bet: string, combo: string, payout: number};
type Bet = {id: number, race_id: string, date: string, unit: number, combos: string[]};
const win3 = (refund: Refund[] | undefined) => (refund ?? []).filter(x => x.bet === "3連単" && x.payout > 0);

// その日の、必要なレースの3連単の払戻
async function refunds(date: string, ids: Set<string>): Promise<Record<string, Refund[]>> {
  const out: Record<string, Refund[]> = {};
  const a = await fetch(`${RAW}live/${date}-results.json?t=${Date.now()}`);
  if (a.ok) {
    const x = await a.json();
    for (const id of ids) { const w = win3(x[id]?.refund); if (w.length) out[id] = w; }
  } else await a.body?.cancel();
  if (Object.keys(out).length === ids.size) return out;
  const b = await fetch(`${RAW}races/${date.slice(0, 4)}/${date}.jsonl.gz`);
  if (!b.ok || !b.body) { await b.body?.cancel(); return out; }
  const txt = await new Response(b.body.pipeThrough(new DecompressionStream("gzip"))).text();
  for (const l of txt.split("\n")) {
    if (!l || ![...ids].some(id => !out[id] && l.includes(id))) continue;
    const r = JSON.parse(l), w = win3(r.refund);
    if (ids.has(r.race_id) && w.length) out[r.race_id] = w;
  }
  return out;
}
async function settle() {
  const open: Bet[] = await rpc("keirin_note_open");
  const by = new Map<string, Bet[]>();
  for (const b of open) by.set(b.date, [...(by.get(b.date) ?? []), b]);
  for (const [date, bs] of by) {
    try {
      const res = await refunds(date, new Set(bs.map(b => b.race_id)));
      for (const b of bs) {
        const w = res[b.race_id];
        if (!w) continue;
        const got = w.filter(x => b.combos.includes(x.combo));
        await rpc("keirin_note_settle", {p_id: b.id, p_hit: got.length > 0, p_result: w.map(x => x.combo).join("・"),
          p_payout: Math.round(got.reduce((s, x) => s + x.payout, 0) * b.unit / 100)});
      }
    } catch (e) { console.log(`! 結果を付けられない ${date} ${e}`); }   // 1日分の失敗で全体を止めない
  }
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", {headers: CORS});
  const send = (body: string, status = 200) => new Response(body, {status, headers: {...CORS, "Content-Type": "application/json"}});
  if (cache && Date.now() - cache.t < 30000) return send(cache.body);
  try {
    try { await settle(); } catch (e) { console.log(`! 結果付けに失敗 ${e}`); }
    const at = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16).replace("T", " ");
    const body = JSON.stringify({at, notes: await rpc("keirin_note_public")});
    cache = {t: Date.now(), body};
    return send(body);
  } catch (e) {
    console.log(`! ${e}`);
    return send(JSON.stringify({error: "成績を読み込めませんでした"}), 502);
  }
});
