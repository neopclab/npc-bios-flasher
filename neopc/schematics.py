"""Scalable hardware illustrations for the selected adapter and flash engine."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def _fan(x, y, accent):
    blades = "".join(
        f'<path transform="rotate({angle})" d="M-3-8C-16-19-11-27-4-31Q4-33 12-29C4-25 2-20 4-9Z" '
        'fill="url(#blade)" stroke="#d4aab6" stroke-opacity=".3" stroke-width=".45"/>'
        for angle in range(0,360,36)
    )
    return f"""
    <g transform="translate({x} {y})">
        <circle r="36.5" stroke="#a07180" stroke-width="1.2" fill="#120d15"/>
        <circle r="34" fill="#211923" stroke="#07070b" stroke-width="2.8"/>
        {blades}
        <circle r="11" fill="#140e15" stroke="#59444e" stroke-width="1.4"/>
        <circle r="8.5" fill="url(#steel)" stroke="#2e222a"/>
        <path d="m-4 4 2-8 4 8 2-8" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linejoin="round"/>
    </g>"""


def _gpu(accent):
    contacts = "".join(f'<path d="M{x} 105v6"/>' for x in range(55,143,4) if x != 79)
    ribs = "".join(f'<path d="M{x} 18l4-4"/>' for x in range(42,198,4))
    ports = "".join(f'<rect x="10" y="{y}" width="5" height="12" rx="1.2"/>' for y in (29,47,65,83))
    return f"""
    <g transform="translate(5 7) rotate(-7 114 62)">
      <path d="M16 25 36 12H199L218 25V93L200 106H19Z" fill="#100a11" stroke="#18101a" stroke-width="3"/>
      <path d="M10 21 32 9H195L216 21 210 26H17Z" fill="url(#steel)" stroke="#bc909d" stroke-width=".7"/>
      <path d="M35 19 44 12H197L207 19Z" fill="#100c12"/>
      <g stroke="#a57c89" stroke-width="1">{ribs}</g>
      <path d="M16 101H200L207 96V105H148L143 109H50L46 105H16Z" fill="#362832" stroke="#130b11"/>
      <path d="M52 104H145V112H85V109H79V112H52Z" fill="#a36643"/>
      <g stroke="#ffca83" stroke-width="2">{contacts}</g>
      <path d="M3 9H17V106H12V117H8V103H6V14H3Z" fill="url(#edge)" stroke="#fee7eb" stroke-width=".55"/>
      <g fill="#30242b">{ports}</g>
      <path d="M18 20H201L216 31V88L201 101H18Z" fill="url(#shroud)" stroke="#cf99a7" stroke-width="1.15"/>
      <path d="M21 23H94L114 40 133 23H197L213 34V84L198 98H133L114 81 94 98H21Z" fill="#1a111c" stroke="#67414f"/>
      <path d="M21 98V82L36 96H92L108 81 117 79 135 96H192L208 82 201 96 195 101H130L115 88 98 101H21Z" fill="url(#edge)"/>
      <path d="M22 22H97L114 37 131 22H195L211 35" fill="none" stroke="{accent}" stroke-width="2.5"/>
      <path d="M21 32V24H31M193 97H200L212 86" fill="none" stroke="#fff1e9" stroke-width="1.5"/>
      <path d="M107 40 115 45 123 40V80L115 74 107 80Z" fill="url(#steel)"/>
      <path d="M110 54l10-6m-10 14 10-6m-10 14 10-6" stroke="#170f16" stroke-width="2"/>
      {_fan(65,60,accent)}
      {_fan(164,60,accent)}
      <g fill="#dec3cc"><circle cx="24" cy="29" r="1.6"/><circle cx="24" cy="93" r="1.6"/>
      <circle cx="206" cy="39" r="1.5"/><circle cx="206" cy="81" r="1.5"/></g>
    </g>"""


def _chip(accent, family):
    pins = "".join(f'<path d="M{x} 12V26M{x} 104V118"/>' for x in range(84,153,8))
    tracks = "".join(f'<path d="M65 {y}H78M158 {y}H171"/>' for y in range(33,99,8))
    code = {"nv":"NV","amd":"AMD"}.get(family,"")
    if code:
        marking = f'<text x="118" y="72" text-anchor="middle" font-family="Segoe UI" font-size="20" font-weight="bold" fill="{accent}">{code}</text>'
    else:
        marking = f'<path d="M109 74l4-18 10 18 4-18" stroke="{accent}" stroke-width="4" stroke-linejoin="round" fill="none"/>'
    return f"""
    <g stroke="#e18ba2" stroke-width="1.3" fill="none" opacity=".67">
      <path d="M18 27h29l15 15h17M5 58h73M31 104h12l19-21h16M20 78h15l8-8h35"/>
      <path d="M154 42h20l17-17h24M161 58h43l12 12h11M156 78h22l23 22h19"/>
      <circle cx="18" cy="27" r="3"/><circle cx="31" cy="104" r="3"/><circle cx="20" cy="78" r="2"/>
      <circle cx="215" cy="25" r="3"/><circle cx="220" cy="100" r="3"/>
    </g>
    <g stroke="#f5b8b7" stroke-width="3.6" stroke-linecap="round">{pins}{tracks}</g>
    <rect x="74" y="23" width="88" height="88" rx="10" fill="#110911"/>
    <rect x="74" y="21" width="88" height="88" rx="10" fill="url(#steel)" stroke="#bf889a" stroke-width="1.4"/>
    <rect x="79" y="26" width="78" height="78" rx="7" fill="#251723" stroke="#110c11" stroke-width="2"/>
    <rect x="87" y="34" width="62" height="62" rx="5" fill="url(#shroud)" stroke="#e486a2" stroke-width="1.5"/>
    <rect x="91" y="38" width="54" height="54" rx="3" fill="#210f1b" stroke="#935365" stroke-width=".8"/>
    <circle cx="84" cy="31" r="1.8" fill="#fff2f1"/>
    {marking}
    """


@lru_cache(maxsize=6)
def diagram(kind, family):
    accent = {"nv":"#ffb3c5","amd":"#ff987c"}.get(family,"#e0b9c8")
    art = _gpu(accent) if kind == "gpu" else _chip(accent,family)
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 236 134">
        <defs>
            <linearGradient id="steel" x1="0" y1="0" x2=".3" y2="1">
                <stop stop-color="#c8b1bc"/><stop offset=".36" stop-color="#5a4751"/>
                <stop offset=".7" stop-color="#251c26"/><stop offset="1" stop-color="#927681"/>
            </linearGradient>
            <linearGradient id="edge" x1="0" y1="0" x2="1" y2="0">
                <stop stop-color="#98858b"/><stop offset=".4" stop-color="#ebd9d9"/>
                <stop offset="1" stop-color="#6f5264"/>
            </linearGradient>
            <linearGradient id="shroud" x1="0" y1="0" x2=".85" y2="1">
                <stop stop-color="#b77a90"/><stop offset=".32" stop-color="#54313f"/>
                <stop offset=".55" stop-color="#251722"/><stop offset="1" stop-color="#754554"/>
            </linearGradient>
            <linearGradient id="blade" x1="0" y1="0" x2="1" y2=".9">
                <stop stop-color="#bfa1af"/><stop offset=".42" stop-color="#665563"/>
                <stop offset="1" stop-color="#211b24"/>
            </linearGradient>
        </defs>
        {art}
    </svg>"""
    canvas = QPixmap(708,402)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    QSvgRenderer(QByteArray(svg.encode())).render(painter,QRectF(canvas.rect()))
    painter.end()
    canvas.setDevicePixelRatio(3)
    return canvas
