/* Pure JS ISO/IEC 18004 QR Code Generator (Byte Mode, Error Correction Level M, Versions 1-10).
 * Mirrors qr_generator.py so QR Share & Singpass QR work offline and on GitHub Pages too. */
(function (global) {
  "use strict";

  const EC_M_PARAMS = {
    1: [26, 10, [[1, 16]]],
    2: [44, 16, [[1, 28]]],
    3: [70, 26, [[1, 44]]],
    4: [100, 18, [[2, 32]]],
    5: [134, 24, [[2, 43]]],
    6: [172, 16, [[4, 27]]],
    7: [196, 18, [[4, 31]]],
    8: [242, 22, [[2, 38], [2, 39]]],
    9: [292, 22, [[3, 36], [2, 37]]],
    10: [346, 26, [[4, 43], [1, 44]]],
  };

  const ALIGN_CENTERS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
  };

  const GF_EXP = new Uint8Array(512);
  const GF_LOG = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return GF_EXP[GF_LOG[a] + GF_LOG[b]];
  }

  function rsGenerator(deg) {
    let poly = [1];
    for (let i = 0; i < deg; i++) {
      const root = GF_EXP[i];
      const next = new Array(poly.length + 1).fill(0);
      for (let j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], root);
      }
      poly = next;
    }
    return poly;
  }

  function rsEncode(data, ecLen) {
    const gen = rsGenerator(ecLen);
    const rem = data.concat(new Array(ecLen).fill(0));
    for (let i = 0; i < data.length; i++) {
      const factor = rem[i];
      if (factor !== 0) {
        for (let j = 1; j < gen.length; j++) {
          rem[i + j] ^= gfMul(gen[j], factor);
        }
      }
    }
    return rem.slice(data.length);
  }

  function utf8Bytes(str) {
    return Array.from(new TextEncoder().encode(str));
  }

  function selectVersion(byteLen) {
    for (let v = 1; v <= 10; v++) {
      const groups = EC_M_PARAMS[v][2];
      const totalData = groups.reduce((s, g) => s + g[0] * g[1], 0);
      const cBits = v <= 9 ? 8 : 16;
      if (4 + cBits + byteLen * 8 <= totalData * 8) return v;
    }
    throw new Error("URL too long for QR v1-10");
  }

  function encodeData(bytes, version) {
    const groups = EC_M_PARAMS[version][2];
    const totalData = groups.reduce((s, g) => s + g[0] * g[1], 0);
    const cBits = version <= 9 ? 8 : 16;
    const bits = [];
    const pushBits = (val, len) => {
      for (let s = len - 1; s >= 0; s--) bits.push((val >> s) & 1);
    };
    pushBits(0b0100, 4);
    pushBits(bytes.length, cBits);
    for (const b of bytes) pushBits(b, 8);
    pushBits(0, Math.min(4, totalData * 8 - bits.length));
    while (bits.length % 8 !== 0) bits.push(0);

    const cw = [];
    for (let i = 0; i < bits.length; i += 8) {
      let v = 0;
      for (let j = 0; j < 8; j++) v = (v << 1) | bits[i + j];
      cw.push(v);
    }
    const pads = [0xec, 0x11];
    let p = 0;
    while (cw.length < totalData) cw.push(pads[p++ % 2]);
    return cw;
  }

  function interleave(dataCw, version) {
    const ecLen = EC_M_PARAMS[version][1];
    const groups = EC_M_PARAMS[version][2];
    const dBlocks = [];
    const eBlocks = [];
    let off = 0;
    for (const [cnt, len] of groups) {
      for (let i = 0; i < cnt; i++) {
        const blk = dataCw.slice(off, off + len);
        off += len;
        dBlocks.push(blk);
        eBlocks.push(rsEncode(blk, ecLen));
      }
    }
    const out = [];
    const maxLen = Math.max(...dBlocks.map((b) => b.length));
    for (let i = 0; i < maxLen; i++) {
      for (const blk of dBlocks) if (i < blk.length) out.push(blk[i]);
    }
    for (let i = 0; i < ecLen; i++) {
      for (const eblk of eBlocks) out.push(eblk[i]);
    }
    return out;
  }

  function formatBits(mask) {
    const data = mask & 7;
    let rem = data << 10;
    for (let i = 4; i >= 0; i--) {
      if (rem & (1 << (i + 10))) rem ^= 0x537 << i;
    }
    return ((data << 10) | rem) ^ 0x5412;
  }

  function versionBits(v) {
    let rem = v << 12;
    for (let i = 5; i >= 0; i--) {
      if (rem & (1 << (i + 12))) rem ^= 0x1f25 << i;
    }
    return (v << 12) | rem;
  }

  function maskCond(mask, r, c) {
    switch (mask) {
      case 0: return (r + c) % 2 === 0;
      case 1: return r % 2 === 0;
      case 2: return c % 3 === 0;
      case 3: return (r + c) % 3 === 0;
      case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
      case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
      case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
      default: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
    }
  }

  function penaltyScore(mat) {
    const n = mat.length;
    let pen = 0;
    for (let r = 0; r < n; r++) {
      let run = 1;
      for (let c = 1; c < n; c++) {
        if (mat[r][c] === mat[r][c - 1]) run++;
        else { if (run >= 5) pen += 3 + (run - 5); run = 1; }
      }
      if (run >= 5) pen += 3 + (run - 5);
    }
    for (let c = 0; c < n; c++) {
      let run = 1;
      for (let r = 1; r < n; r++) {
        if (mat[r][c] === mat[r - 1][c]) run++;
        else { if (run >= 5) pen += 3 + (run - 5); run = 1; }
      }
      if (run >= 5) pen += 3 + (run - 5);
    }
    for (let r = 0; r < n - 1; r++) {
      for (let c = 0; c < n - 1; c++) {
        const v = mat[r][c];
        if (v === mat[r][c + 1] && v === mat[r + 1][c] && v === mat[r + 1][c + 1]) pen += 3;
      }
    }
    let dark = 0;
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (mat[r][c]) dark++;
    pen += Math.floor(Math.abs(Math.floor((dark * 100) / (n * n)) - 50) / 5) * 10;
    return pen;
  }

  function generateMatrix(text) {
    const bytes = utf8Bytes(text);
    const version = selectVersion(bytes.length);
    const size = 17 + 4 * version;
    const mod = Array.from({ length: size }, () => new Array(size).fill(false));
    const fn = Array.from({ length: size }, () => new Array(size).fill(false));

    const setFn = (r, c, val) => {
      if (r >= 0 && r < size && c >= 0 && c < size) {
        mod[r][c] = val;
        fn[r][c] = true;
      }
    };
    const drawFinder = (top, left) => {
      for (let dr = -1; dr <= 7; dr++) {
        for (let dc = -1; dc <= 7; dc++) {
          const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
          const dark = inBox && (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
          setFn(top + dr, left + dc, dark);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    for (let i = 8; i < size - 8; i++) {
      setFn(6, i, i % 2 === 0);
      setFn(i, 6, i % 2 === 0);
    }

    for (const rc of ALIGN_CENTERS[version]) {
      for (const cc of ALIGN_CENTERS[version]) {
        if ((rc <= 8 && cc <= 8) || (rc <= 8 && cc >= size - 9) || (rc >= size - 9 && cc <= 8)) continue;
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            setFn(rc + dr, cc + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
          }
        }
      }
    }

    for (let i = 0; i < 9; i++) {
      if (i !== 6) { setFn(8, i, false); setFn(i, 8, false); }
    }
    for (let i = 0; i < 8; i++) setFn(8, size - 1 - i, false);
    for (let i = 0; i < 7; i++) setFn(size - 1 - i, 8, false);
    setFn(size - 8, 8, true);

    if (version >= 7) {
      const vb = versionBits(version);
      for (let i = 0; i < 18; i++) {
        const bit = Boolean((vb >> i) & 1);
        const a = size - 11 + (i % 3);
        const b = Math.floor(i / 3);
        setFn(b, a, bit);
        setFn(a, b, bit);
      }
    }

    const finalCw = interleave(encodeData(bytes, version), version);
    const bits = [];
    for (const cw of finalCw) {
      for (let s = 7; s >= 0; s--) bits.push(Boolean((cw >> s) & 1));
    }

    let bIdx = 0;
    let up = true;
    for (let col = size - 1; col > 0; col -= 2) {
      if (col === 6) col -= 1;
      for (let step = 0; step < size; step++) {
        const r = up ? size - 1 - step : step;
        for (const c of [col, col - 1]) {
          if (!fn[r][c]) {
            mod[r][c] = bIdx < bits.length ? bits[bIdx++] : false;
          }
        }
      }
      up = !up;
    }

    const coords1 = [
      [8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8],
      [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8],
    ];
    const coords2 = [
      [size - 1, 8], [size - 2, 8], [size - 3, 8], [size - 4, 8],
      [size - 5, 8], [size - 6, 8], [size - 7, 8],
      [8, size - 8], [8, size - 7], [8, size - 6], [8, size - 5],
      [8, size - 4], [8, size - 3], [8, size - 2], [8, size - 1],
    ];

    let best = null;
    let bestPen = Infinity;
    for (let m = 0; m < 8; m++) {
      const cand = mod.map((row) => row.slice());
      for (let r = 0; r < size; r++) {
        for (let c = 0; c < size; c++) {
          if (!fn[r][c] && maskCond(m, r, c)) cand[r][c] = !cand[r][c];
        }
      }
      const fmt = formatBits(m);
      for (let idx = 0; idx < 15; idx++) {
        const bit = Boolean((fmt >> (14 - idx)) & 1);
        cand[coords1[idx][0]][coords1[idx][1]] = bit;
        cand[coords2[idx][0]][coords2[idx][1]] = bit;
      }
      const p = penaltyScore(cand);
      if (p < bestPen) {
        bestPen = p;
        best = cand;
      }
    }
    return best;
  }

  function renderSvg(text, sizePx = 220, dark = "#0f172a", light = "#ffffff") {
    const mat = generateMatrix(text);
    const n = mat.length;
    const qz = 4;
    const vb = n + qz * 2;
    let rects = "";
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (mat[r][c]) rects += `<rect x="${c + qz}" y="${r + qz}" width="1" height="1"/>`;
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${sizePx}" height="${sizePx}" viewBox="0 0 ${vb} ${vb}" shape-rendering="crispEdges" role="img" aria-label="QR Code"><rect width="${vb}" height="${vb}" fill="${light}"/><g fill="${dark}">${rects}</g></svg>`;
  }

  function renderCanvasDataUrl(text, scale = 8) {
    const mat = generateMatrix(text);
    const n = mat.length;
    const qz = 4;
    const total = (n + qz * 2) * scale;
    const canvas = document.createElement("canvas");
    canvas.width = total;
    canvas.height = total;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, total, total);
    ctx.fillStyle = "#0f172a";
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (mat[r][c]) {
          ctx.fillRect((c + qz) * scale, (r + qz) * scale, scale, scale);
        }
      }
    }
    return canvas.toDataURL("image/png");
  }

  global.SkillPulseQR = { generateMatrix, renderSvg, renderCanvasDataUrl };
})(window);
