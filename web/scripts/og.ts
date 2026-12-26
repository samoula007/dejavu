// Redraws public/og.png, the picture shown when a page is shared. Run: node scripts/og.ts
// It uses no patient image on purpose.
import sharp from "sharp";
const lines = (x: number, w: number) => `<rect x="${x}" y="95" width="${w}" height="440" fill="none" stroke="#161b17" stroke-width="2"/>`;
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630"><rect width="1200" height="630" fill="#dfe5de"/>
<rect x="150" y="95" width="900" height="440" fill="#eaeee9"/>${lines(150, 900)}<rect x="142" y="87" width="916" height="456" fill="none" stroke="#161b17" stroke-width="2"/>
<rect x="195" y="150" width="360" height="330" fill="#161b17"/><path d="M600 95L905 20V610L600 535Z" fill="#cdd6cc" stroke="#161b17" stroke-width="2"/><path d="M640 148L865 104V526L640 482Z" fill="#7a1f2b"/></svg>`;
await sharp(Buffer.from(svg)).png({ palette: true }).toFile("public/og.png");
