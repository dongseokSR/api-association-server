"""
VIN 저장 서버
- 웹 브라우저에서 http://localhost:10000 으로 접속
- Zone 1, Zone 2 각각 VIN 하나씩 보관
- 바코드 형식: VIN,VEHICLE_TYPE  (예: 1HGBH41JXMN109186,SUV)
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import sqlite3
from datetime import datetime

VEHICLE_TYPES = ["Sedan", "SUV", "Truck", "Van"]
ZONES = [1, 2]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="VIN Storage Server",
    description="Zone별 VIN 저장 서버",
    version="2.0.0",
    lifespan=lifespan
)

DB_PATH = "vins.db"


# ─────────────────────────────────────────────
# 데이터베이스
# ─────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            zone_id      INTEGER PRIMARY KEY,
            vin          TEXT    DEFAULT '',
            vehicle_type TEXT    DEFAULT '',
            updated_at   TEXT    DEFAULT ''
        )
    """)
    for z in ZONES:
        conn.execute("INSERT OR IGNORE INTO zones (zone_id) VALUES (?)", (z,))
    conn.commit()
    conn.close()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ─────────────────────────────────────────────
# 웹 UI
# ─────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def home():
    conn = get_db()
    zones = {row["zone_id"]: dict(row) for row in conn.execute("SELECT * FROM zones ORDER BY zone_id").fetchall()}
    conn.close()

    type_options = "".join(f"<option>{t}</option>" for t in VEHICLE_TYPES)

    def zone_panel(zid):
        z        = zones.get(zid, {})
        vin      = z.get("vin") or ""
        vtype    = z.get("vehicle_type") or ""
        updated  = z.get("updated_at") or "-"
        vin_disp = f"<b>{vin}</b>" if vin else "<span style='color:#aaa'>empty</span>"
        type_disp = f" &nbsp;·&nbsp; {vtype}" if vtype else ""
        return f"""
        <div class="zone" id="zone{zid}">
            <div class="zone-title">Zone {zid}</div>
            <div class="zone-current" onclick="inspect({zid})" title="Click to see JSON">
                {vin_disp}{type_disp}
                <span class="zone-date">{updated}</span>
            </div>
            <div class="row">
                <input id="vin{zid}" placeholder="VIN  (or scan barcode)" />
                <select id="vtype{zid}">{type_options}</select>
            </div>
            <button onclick="setZone({zid})">Set Zone {zid}</button>
            <button class="btn-clr" onclick="clearZone({zid})">Clear</button>
            <pre id="log{zid}"></pre>
        </div>"""

    panels = zone_panel(1) + zone_panel(2)

    zone_js = ""
    for z in ZONES:
        zone_js += f"""
    document.getElementById('vin{z}').addEventListener('keypress', e => {{ if (e.key === 'Enter') setZone({z}); }});
    document.getElementById('vin{z}').addEventListener('input', () => {{
        const val = document.getElementById('vin{z}').value;
        const comma = val.indexOf(',');
        if (comma !== -1) {{
            const vin  = val.slice(0, comma).trim();
            const type = val.slice(comma + 1).trim();
            document.getElementById('vin{z}').value = vin;
            const sel = document.getElementById('vtype{z}');
            const match = [...sel.options].find(o => o.value.toLowerCase() === type.toLowerCase());
            if (match) sel.value = match.value;
        }}
    }});"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>VIN Storage</title>
    <style>
        body {{ font-family: monospace; max-width: 800px; margin: 40px auto; padding: 0 20px; color: #222; }}
        h1 {{ font-size: 18px; margin-bottom: 4px; }}
        .hint {{ font-size: 11px; color: #aaa; margin-bottom: 20px; }}
        .zones {{ display: flex; gap: 20px; }}
        .zone {{
            flex: 1; border: 1px solid #ccc; padding: 16px;
            border-radius: 4px;
        }}
        .zone-title {{ font-weight: bold; font-size: 15px; margin-bottom: 10px; }}
        .zone-current {{
            min-height: 36px; padding: 8px; background: #f6f6f6;
            border: 1px solid #ddd; margin-bottom: 10px;
            cursor: pointer; font-size: 14px; border-radius: 2px;
        }}
        .zone-current:hover {{ background: #eef; }}
        .zone-date {{ display: block; font-size: 11px; color: #aaa; margin-top: 4px; }}
        .row {{ display: flex; gap: 6px; margin-bottom: 6px; }}
        input, select {{
            padding: 6px 8px; font-size: 13px; font-family: monospace;
            border: 1px solid #ccc; background: #fff;
        }}
        input {{ flex: 1; min-width: 0; }}
        select {{ min-width: 90px; }}
        button {{
            padding: 6px 12px; font-size: 13px; cursor: pointer;
            border: 1px solid #ccc; background: #fff; margin-right: 4px;
        }}
        button:hover {{ background: #f0f0f0; }}
        .btn-clr {{ color: #c00; }}
        .msg {{ font-size: 13px; margin: 12px 0 4px; min-height: 18px; color: #c00; }}
        .ok {{ color: #080; }}
        pre {{
            background: #f6f6f6; border: 1px solid #ddd;
            padding: 8px 10px; font-size: 11px;
            overflow-x: auto; display: none; margin-top: 10px;
            white-space: pre-wrap; word-break: break-all;
        }}
    </style>
</head>
<body>
    <h1>VIN Storage</h1>
    <p class="hint">Barcode format: VIN,VehicleType &nbsp;|&nbsp; e.g. 1HGBH41JXMN109186,SUV &nbsp;|&nbsp; Click zone to see JSON</p>

    <div class="zones">
        {panels}
    </div>

    <div id="msg" class="msg"></div>

<script>
    // 페이지 로드 시 각 zone JSON 자동 표시
    [1, 2].forEach(zid => inspect(zid));

    // 각 zone 입력창에 바코드 파싱 + Enter 연결
    {zone_js}

    function showMsg(text, ok) {{
        const el = document.getElementById('msg');
        el.textContent = text;
        el.className = 'msg' + (ok ? ' ok' : '');
    }}

    function showLog(zid, method, url, status, response) {{
        const log = document.getElementById('log' + zid);
        log.textContent = [
            'Method:   ' + method,
            'URL:      ' + url,
            'Status:   ' + status,
            'Response:',
            JSON.stringify(response, null, 2)
        ].join('\\n');
        log.style.display = 'block';
    }}

    async function setZone(zid) {{
        const vin          = document.getElementById('vin' + zid).value.trim();
        const vehicle_type = document.getElementById('vtype' + zid).value;
        if (!vin) return showMsg('Enter a VIN.');
        const body = {{ vin, vehicle_type }};
        const res  = await fetch('/api/zone/' + zid, {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json'}},
            body: JSON.stringify(body)
        }});
        const data = await res.json();
        if (res.ok) {{
            updateZoneDisplay(zid, vin, vehicle_type, data.updated_at || '');
            document.getElementById('vin' + zid).value = '';
            showMsg('Zone ' + zid + ' set: ' + vin, true);
            inspect(zid);
        }} else {{
            showMsg(data.detail);
        }}
    }}

    async function clearZone(zid) {{
        const res = await fetch('/api/zone/' + zid, {{ method: 'DELETE' }});
        if (res.ok) {{
            updateZoneDisplay(zid, '', '', '');
            inspect(zid);
        }}
    }}

    function updateZoneDisplay(zid, vin, vtype, updated) {{
        const cur = document.querySelector('#zone' + zid + ' .zone-current');
        const vinHtml  = vin   ? '<b>' + vin + '</b>' : '<span style="color:#aaa">empty</span>';
        const typeHtml = vtype ? ' &nbsp;·&nbsp; ' + vtype : '';
        cur.innerHTML  = vinHtml + typeHtml + '<span class="zone-date">' + (updated || '-') + '</span>';
    }}

    async function inspect(zid) {{
        const res  = await fetch('/api/zone/' + zid);
        const data = await res.json();
        showLog(zid, 'GET', '/api/zone/' + zid, res.status, data);
    }}
</script>
</body>
</html>
"""


# ─────────────────────────────────────────────
# REST API
# ─────────────────────────────────────────────

@app.get("/api/zones", summary="Get all zones")
async def get_zones():
    conn = get_db()
    rows = conn.execute("SELECT * FROM zones ORDER BY zone_id").fetchall()
    conn.close()
    return {"zones": [dict(r) for r in rows]}


@app.get("/api/zone/{zone_id}", summary="Get VIN for a zone")
async def get_zone(zone_id: int):
    if zone_id not in ZONES:
        return JSONResponse({"detail": f"zone {zone_id} does not exist"}, status_code=404)
    conn = get_db()
    row = conn.execute("SELECT * FROM zones WHERE zone_id = ?", (zone_id,)).fetchone()
    conn.close()
    return dict(row)


@app.post("/api/zone/{zone_id}", summary="Set VIN for a zone")
async def set_zone(zone_id: int, request: Request):
    """
    Request body (JSON):
    {
        "vin":          "1HGBH41JXMN109186",  ← required
        "vehicle_type": "SUV"                  ← optional
    }
    """
    if zone_id not in ZONES:
        return JSONResponse({"detail": f"zone {zone_id} does not exist"}, status_code=404)
    body         = await request.json()
    vin          = body.get("vin", "").strip()
    vehicle_type = body.get("vehicle_type", "").strip()
    if not vin:
        return JSONResponse({"detail": "vin is required"}, status_code=400)
    conn = get_db()
    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE zones SET vin=?, vehicle_type=?, updated_at=? WHERE zone_id=?",
        (vin, vehicle_type, updated_at, zone_id)
    )
    conn.commit()
    conn.close()
    return {"message": "saved", "zone_id": zone_id, "vin": vin, "vehicle_type": vehicle_type, "updated_at": updated_at}


@app.delete("/api/zone/{zone_id}", summary="Clear a zone")
async def clear_zone(zone_id: int):
    if zone_id not in ZONES:
        return JSONResponse({"detail": f"zone {zone_id} does not exist"}, status_code=404)
    conn = get_db()
    conn.execute("UPDATE zones SET vin='', vehicle_type='', updated_at='' WHERE zone_id=?", (zone_id,))
    conn.commit()
    conn.close()
    return {"message": "cleared", "zone_id": zone_id}


# ─────────────────────────────────────────────
# 서버 실행
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    print("=" * 50)
    print("  VIN Storage Server")
    print("  Browser : http://localhost:10000")
    print("  API docs: http://localhost:10000/docs")
    print("=" * 50)
    uvicorn.run(app, host="0.0.0.0", port=10000)
