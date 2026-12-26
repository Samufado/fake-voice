"""
Fake Voice: faz você aparecer mutado ou ensurdecido numa call do Discord.

Duas opções: copiar o script pra colar no console, ou "Ligar sozinho", que abre o Discord (normal, PTB ou Canary) com o painel dentro
(classe Automatico). A aba Insígnias usa o mesmo caminho pra mostrar jogos no perfil (insignias.js). Nada disso muda arquivo do Discord, lê o token ou deixa porta aberta no PC.
A internet é usada só pra conferir a key e procurar versão nova.

As telas Ativar key, Perfil, Atualizando e Erro são as mesmas dos outros apps (Mira, ZTK Otimizador e CL).
Mudou texto ou ordem nelas? Mudar igual no CL.pyw e em "3 Apps\\Comum".
"""

import base64
import ctypes
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
import tkinter.font as tkfont
import urllib.error
import urllib.request

# No projeto ficam None e o app lê o fakevoice.js e o insignias.js do lado. O montar.py põe o texto deles aqui
# dentro: assim a atualização automática, que troca um arquivo só, leva os scripts novos junto.
SCRIPT_JS = r'''/* Fake Voice
   Muda só o que os outros veem (mutado/ensurdecido). NAO desliga o microfone. */
(() => {
  if (window.__fakeVoice) window.__fakeVoice.desligar();
  // se a versao antiga estiver carregada, deixa ela sem efeito
  if (window.fakeVoiceConfig) { window.fakeVoiceConfig.fakeMute = false; window.fakeVoiceConfig.fakeDeafen = false; }
  document.getElementById("fv-control-panel")?.remove();

  const cfg = { mute: false, deafen: false };
  let real = null;          // ultimo estado verdadeiro que o Discord mandou
  let socket = null, sendAntes = null, tinhaProprio = false, meuSend = null, statusEl = null;

  const status = (t, c = "#ff85c1") => { if (statusEl) { statusEl.textContent = t; statusEl.style.color = c; } };
  const aplicar = (d) => ({
    ...d,
    self_mute: !!d.self_mute || cfg.mute || cfg.deafen,
    self_deaf: !!d.self_deaf || cfg.deafen,
  });

  function acharSocket() {
    if (!window.webpackChunkdiscord_app) return null;
    // a pagina tem varios carregadores de modulos (web, sentry...) e todos respondem: so um tem a conexao
    const reqs = [];
    window.webpackChunkdiscord_app.push([[Symbol()], {}, (r) => { reqs.push(r); }]);
    window.webpackChunkdiscord_app.pop();
    for (const mod of reqs.flatMap((r) => Object.values(r?.c || {}))) {
      let exps;
      try { exps = Object.values(mod?.exports || {}); } catch { continue; }
      for (const e of exps) {
        try {
          if (typeof e?.getSocket !== "function") continue;
          const s = e.getSocket();
          if (typeof s?.send === "function" && typeof s?.voiceStateUpdate === "function") return s;
        } catch {}
      }
    }
    return null;
  }

  function sincronizar() {
    if (!socket) return;   // o aviso de que esta procurando ja esta na tela
    if (!real) return status("Mute e desmute 1x no Discord");
    if (!real.channel_id) return status("Entre em uma call");
    sendAntes.call(socket, 4, aplicar(real));
    status("✅ Sincronizado!", "#3dd68c");
  }

  function desligar() {
    clearTimeout(procura);
    const estava = cfg.mute || cfg.deafen;
    cfg.mute = cfg.deafen = false;
    if (socket) {
      if (estava && real?.channel_id) sendAntes.call(socket, 4, { ...real });
      // so desfaz se ninguem colocou outra camada por cima
      if (socket.send === meuSend) { if (tinhaProprio) socket.send = sendAntes; else delete socket.send; }
    }
    document.removeEventListener("mousemove", mover);
    document.removeEventListener("mouseup", soltar);
    document.removeEventListener("keydown", tecla, true);
    painel.remove();
    delete window.__fakeVoice;
  }

  // ---------- painel ----------
  const el = (tag, css, texto) => {
    const n = document.createElement(tag);
    n.style.cssText = css || "";
    if (texto) n.textContent = texto;
    return n;
  };
  const painel = el("div", "position:fixed;bottom:80px;left:20px;width:250px;background:#0d0d0f;border:1.5px solid #ff2a85;" +
    "border-radius:10px;box-shadow:0 8px 25px rgba(255,42,133,.25);font:600 13px 'gg sans','Segoe UI',sans-serif;" +
    "color:#fff;z-index:999999;user-select:none;overflow:hidden");
  painel.id = "fv-control-panel";
  const topo = el("div", "display:flex;justify-content:space-between;padding:10px 12px;background:#050506;color:#ff4da6;cursor:move");
  topo.appendChild(el("span", "", "🎙️ Fake Voice"));
  const botoes = el("div", "display:flex;gap:10px");
  const cssBotao = "background:none;border:0;padding:0 2px;color:#ff4da6;cursor:pointer;font-size:14px";
  const minimizar = el("button", cssBotao, "–");
  minimizar.title = "Minimizar";
  // lugar do painel: vale enquanto o Discord estiver aberto (se ele for reposto, volta onde estava)
  const lugar = window.__fvLugar = window.__fvLugar || {};
  const encolher = (some) => {
    lugar.min = some;
    corpo.style.display = some ? "none" : "flex";
    minimizar.textContent = some ? "+" : "–";
    minimizar.title = some ? "Abrir" : "Minimizar";
  };
  minimizar.addEventListener("click", () => encolher(corpo.style.display !== "none"));
  botoes.appendChild(minimizar);
  const fechar = el("button", cssBotao, "✕");
  fechar.title = "Desligar e fechar";
  fechar.addEventListener("click", desligar);
  botoes.appendChild(fechar);
  topo.appendChild(botoes);
  painel.appendChild(topo);
  const corpo = el("div", "padding:12px;display:flex;flex-direction:column;gap:12px");
  const chaves = {};
  for (const [chave, nome, atalho] of [["mute", "Fake Mute", "F8"], ["deafen", "Fake Deafen", "F9"]]) {
    const linha = el("label", "display:flex;justify-content:space-between;align-items:center;cursor:pointer");
    const rotulo = el("span", "", nome);
    rotulo.appendChild(el("span", "margin-left:8px;padding:1px 5px;border-radius:4px;background:#26111c;color:#ff85c1;font-size:10.5px", atalho));
    linha.appendChild(rotulo);
    linha.title = "Atalho: " + atalho + ", com o Discord na frente";
    // a chave: o input fica invisivel por cima (clique e teclado), e a bolinha desliza embaixo
    const trilho = el("span", "position:relative;flex:none;width:38px;height:20px;border-radius:10px;border:1px solid #ff2a8566;" +
      "box-sizing:border-box;background:#26111c;transition:background .15s");
    const bola = el("span", "position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#ff85c1;" +
      "transition:left .15s,background .15s");
    const c = el("input", "position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer");
    c.type = "checkbox";
    c.id = "fv-" + chave;
    chaves[atalho] = c;
    c.addEventListener("change", (e) => {
      const on = e.target.checked;
      cfg[chave] = on;
      trilho.style.background = on ? "#ff2a85" : "#26111c";
      bola.style.left = on ? "20px" : "2px";
      bola.style.background = on ? "#fff" : "#ff85c1";
      sincronizar();
    });
    c.addEventListener("focus", () => { trilho.style.outline = c.matches(":focus-visible") ? "2px solid #fff" : "none"; });
    c.addEventListener("blur", () => { trilho.style.outline = "none"; });
    trilho.appendChild(bola);
    trilho.appendChild(c);
    linha.appendChild(trilho);
    corpo.appendChild(linha);
  }
  statusEl = el("div", "font-size:11.5px;text-align:center;border-top:1px solid #26111c;padding-top:8px");
  corpo.appendChild(statusEl);
  painel.appendChild(corpo);

  let pega = null;
  function por(x, y) {   // nunca sai da janela: sempre sobra o topo pra puxar
    lugar.x = Math.max(0, Math.min(x, window.innerWidth - 250));
    lugar.y = Math.max(0, Math.min(y, window.innerHeight - 40));
    painel.style.left = lugar.x + "px";
    painel.style.top = lugar.y + "px";
    painel.style.bottom = "auto";
  }
  function mover(e) { if (pega) por(e.clientX - pega.x, e.clientY - pega.y); }
  function tecla(e) {
    const c = chaves[e.key];
    if (!c || e.repeat || e.ctrlKey || e.altKey || e.shiftKey || e.metaKey) return;
    e.preventDefault();
    e.stopPropagation();
    c.click();
  }
  function soltar() { pega = null; }
  topo.addEventListener("mousedown", (e) => {
    if (e.target === fechar || e.target === minimizar) return;
    const r = painel.getBoundingClientRect();
    pega = { x: e.clientX - r.left, y: e.clientY - r.top };
  });
  document.addEventListener("mousemove", mover);
  document.addEventListener("mouseup", soltar);
  document.addEventListener("keydown", tecla, true);
  if (lugar.x !== undefined) por(lugar.x, lugar.y);
  if (lugar.min) encolher(true);
  document.body.appendChild(painel);

  // ---------- liga no Discord ----------
  let procura = null, voltas = 0;
  function ligar() {
    socket = acharSocket();
    if (!socket) {   // o Discord ainda esta abrindo (ou sem login): tenta de novo
      status(++voltas < 15 ? "Esperando o Discord conectar..." : "Conexão do Discord não encontrada", voltas < 15 ? undefined : "#ff3366");
      procura = setTimeout(ligar, 2000);
      return;
    }
    tinhaProprio = Object.prototype.hasOwnProperty.call(socket, "send");
    sendAntes = socket.send;
    meuSend = function (op, data, ...resto) {
      if (op === 4 && data && typeof data === "object") {
        real = { ...data };
        data = aplicar(data);
      }
      const r = sendAntes.call(this, op, data, ...resto);
      if (op === 4 && real) real.channel_id ? status("✅ Sincronizado!", "#3dd68c") : status("Entre em uma call");
      return r;
    };
    socket.send = meuSend;
    status("Mute e desmute 1x no Discord");
  }
  ligar();

  window.__fakeVoice = { desligar };
})();
'''
INSIGNIAS_JS = r'''/* Fake Voice: insignias de variedade e de tempo de jogo.
   Variedade: mostra um jogo por vez, 1 minuto cada, ate chegar em 100. Tempo: mostra um jogo so, no tempo real, ate parar. Nao mexe na conta nem le o token. */
(() => {
  if (window.__fvInsignias) return;
  const TOTAL = 100, MINUTO = 61000, ESPERA = 2000, LIMITE = 150;   // LIMITE x ESPERA = 5 min pra pessoa entrar na conta
  const antes = window.__fvInsFeitos || {};      // de onde parou (o Fake Voice guarda): { conta, ids, min, modo, preso }. preso: a rodada ja tinha comecado, so segue na mesma conta
  delete window.__fvInsFeitos;
  const modo = antes.modo === "tempo" ? "tempo" : "variedade";
  const est = { modo, min: 0, fase: "procurando", feitos: 0, total: TOTAL, jogo: "", msg: "Esperando o Discord carregar.", conta: "", ids: [] };
  let timer = null, vigia = null, parou = false, atual = null, api, jogos, fluxo, contas;

  const parte = (e, ...nomes) => {
    // o modulo de idiomas responde qualquer nome: o "__fvNada" serve pra descobrir ele e pular
    try { return !!e && typeof e === "object" && e.__fvNada === undefined && nomes.every((n) => typeof e[n] === "function"); }
    catch { return false; }
  };
  function achar() {
    const reqs = [];
    window.webpackChunkdiscord_app.push([[Symbol()], {}, (r) => { reqs.push(r); }]);
    window.webpackChunkdiscord_app.pop();
    for (const mod of reqs.flatMap((r) => Object.values(r?.c || {}))) {
      let exps;
      try { exps = Object.values(mod?.exports || {}); } catch { continue; }
      for (const e of exps) {
        if (!api && parte(e, "get", "post", "put", "patch", "del")) api = e;
        if (!jogos && parte(e, "getRunningGames", "getGameForPID")) jogos = e;
        if (!fluxo && parte(e, "dispatch", "flushWaitQueue")) fluxo = e;
        if (!contas && parte(e, "getCurrentUser", "getUser")) contas = e;
      }
    }
    return api && jogos && fluxo && contas;
  }

  // ---------- jogo falso na tela ----------
  function por(app) {
    const nome = app.name, pid = 1000 + Math.floor(Math.random() * 30000), start = Date.now();
    const exe = (app.executables?.find((x) => x.os === "win32")?.name || nome.replace(/[\/\\:*?"<>|]/g, "") + ".exe").replace(">", "");
    const jogo = { cmdLine: `C:\\Program Files\\${nome}\\${exe}`, exeName: exe, exePath: `c:/program files/${nome.toLowerCase()}/${exe}`,
      hidden: false, isLauncher: false, id: app.id, name: nome, pid, pidPath: [pid], processName: nome, start };
    const reais = jogos.getRunningGames();
    atual = { jogo, proprios: ["getRunningGames", "getGameForPID"].map((n) => [n, Object.getOwnPropertyDescriptor(jogos, n)]) };
    jogos.getRunningGames = () => [jogo];
    jogos.getGameForPID = (p) => (p === pid ? jogo : undefined);
    fluxo.dispatch({ type: "RUNNING_GAMES_CHANGE", removed: reais, added: [jogo], games: [jogo] });
    fluxo.dispatch({ type: "LOCAL_ACTIVITY_UPDATE", socketId: "fv-insignias", pid,
      activity: { application_id: app.id, name: nome, type: 0, timestamps: { start } } });
  }
  function tirar() {
    if (!atual) return;
    const { jogo, proprios } = atual;
    atual = null;
    for (const [n, d] of proprios) { delete jogos[n]; if (d) Object.defineProperty(jogos, n, d); }
    const reais = jogos.getRunningGames();
    fluxo.dispatch({ type: "LOCAL_ACTIVITY_UPDATE", socketId: "fv-insignias", pid: jogo.pid, activity: null });
    fluxo.dispatch({ type: "RUNNING_GAMES_CHANGE", removed: [jogo], added: reais, games: reais });
  }

  // ---------- a conta ----------
  const naEntrada = () => /^\/(login|register)/.test(window.location?.pathname || "");
  const contaAgora = () => { const u = naEntrada() ? null : contas.getCurrentUser(); return u ? String(u.id) : ""; };
  // a conta caiu ou trocou: para na hora, pra nunca seguir em outra conta
  function mudou() {
    const agora = contaAgora();
    if (agora === est.conta) return false;
    acabar("erro", agora ? "A conta do Discord mudou, então parei." : "A conta saiu do Discord, então parei. Veja se está tudo certo com ela antes de continuar.");
    return true;
  }

  // ---------- andamento ----------
  function acabar(fase, msg) {
    clearTimeout(timer); clearInterval(vigia);
    try { tirar(); } catch {}
    est.fase = fase; est.msg = msg; est.jogo = "";
  }
  const seguro = (f) => async () => {
    try { await f(); } catch (e) { if (!parou) acabar("erro", "O Discord recusou: " + (e?.message || e?.status || "erro desconhecido")); }
  };
  let fila = [];
  const proximo = seguro(() => {
    if (parou || mudou()) return;
    if (atual) { est.ids.push(atual.jogo.id); est.feitos = est.ids.length; tirar(); }
    const app = fila.shift();
    if (est.feitos >= est.total || !app) return acabar("fim", "");
    por(app);
    est.fase = "rodando"; est.jogo = app.name; est.msg = "";
    timer = setTimeout(proximo, MINUTO);
  });
  // tempo de jogo: o mesmo jogo ate a pessoa parar, contando so minuto que passou de verdade
  const minuto = seguro(() => {
    if (parou || mudou()) return;
    est.min++;
    timer = setTimeout(minuto, 60000);
  });
  let voltas = 0;
  const comecar = seguro(async () => {
    if (parou) return;
    const tem = achar(), eu = tem && contaAgora();
    if (antes.preso && antes.conta && (eu ? eu !== antes.conta : naEntrada())) {
      est.conta = antes.conta; est.ids = [...(antes.ids || [])]; est.min = antes.min || 0; est.feitos = est.ids.length;
      return acabar("erro", eu ? "A conta do Discord mudou, então parei." : "A conta saiu do Discord, então parei. Veja se está tudo certo com ela antes de continuar.");
    }
    if (!eu) {
      if (++voltas >= LIMITE) return acabar("erro", tem ? "Entre na sua conta do Discord e comece de novo." : "Não funciona nesta versão do Discord.");
      est.msg = tem ? "Entre na sua conta do Discord." : "Esperando o Discord carregar.";
      timer = setTimeout(comecar, ESPERA);
      return;
    }
    est.conta = eu;
    if (antes.conta === est.conta) { est.ids = [...(antes.ids || [])]; est.min = antes.min || 0; }
    est.feitos = est.ids.length;
    est.msg = "Pegando a lista de jogos.";
    const r = await api.get({ url: "/applications/detectable" });
    if (parou || mudou()) return;
    vigia = setInterval(() => { try { if (!parou) mudou(); } catch {} }, 2000);
    const vistos = new Set(modo === "tempo" ? [] : est.ids);
    const lista = (Array.isArray(r?.body) ? r.body : []).filter((a) => a?.id && a.name && !vistos.has(a.id) && vistos.add(a.id));
    if (!lista.length) return acabar("erro", "O Discord não mandou a lista de jogos.");
    if (modo === "tempo") {
      por(lista[Math.floor(Math.random() * lista.length)]);
      est.fase = "rodando"; est.jogo = atual.jogo.name; est.msg = "";
      timer = setTimeout(minuto, 60000);
      return;
    }
    while (lista.length && fila.length < TOTAL - est.feitos) fila.push(lista.splice(Math.floor(Math.random() * lista.length), 1)[0]);
    est.total = est.feitos + fila.length;
    await proximo();
  });

  window.__fvInsignias = {
    modo,
    estado: () => ({ ...est, ids: [...est.ids] }),
    parar() { parou = true; clearTimeout(timer); clearInterval(vigia); try { tirar(); } catch {} delete window.__fvInsignias; },
  };
  comecar();
})();
'''

# ---------- cores ----------
BG = "#020203"          # espaço: preto
GLASS = "#111319"       # vidro dos cartões (misturado com o fundo)
GLASS_ALPHA = 0.38      # quanto o vidro cobre o que está atrás (0 = invisível, 1 = sólido)
GLASS_LINE = "#262a34"  # borda do vidro
INSET = "#08090c"       # painel sólido do registro
FIELD = "#14161c"       # campos, trilhos
LINE = "#262a34"        # bordas
TEXT = "#eceef3"
MUTED = "#8b909c"
FAINT = "#5b606c"
ACCENT = "#ff2a85"
ACCENT_HOVER = "#ff5fa3"
ACCENT_DIM = "#5c1434"
RED = "#f2555a"
RED_TINT = "#2a1015"
GREEN = "#3dd68c"
YELLOW = "#f5b544"

# fontes (ajustadas em init_fonts conforme o que existe no PC)
F_H2 = F_TITLE = F_BIG = F_VALUE = F_BODY = F_BODY_L = F_LABEL = F_SMALL = F_SMALL_B = F_BTN = F_MONO = None
SCALE = 1.0


def S(v):
    """Converte pixels de design (96 dpi) para pixels reais da tela."""
    return int(round(v * SCALE))


def init_fonts(root):
    global F_H2, F_TITLE, F_BIG, F_VALUE, F_BODY, F_BODY_L, F_LABEL, F_SMALL, F_SMALL_B, F_BTN, F_MONO
    fams = set(tkfont.families(root))

    def pick(*names):
        return next((n for n in names if n in fams), "Segoe UI")

    display = pick("Bahnschrift SemiBold", "Segoe UI Semibold")
    display_light = pick("Bahnschrift Light", "Segoe UI Light")
    body = pick("Segoe UI Variable Text", "Segoe UI")
    body_b = pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold")
    mono = pick("Cascadia Mono", "Consolas")

    F_TITLE = (display, 24)
    F_H2 = (display, 15)
    F_BIG = (display_light, 40)
    F_VALUE = (display, 12)
    F_BODY = (body, 10)
    F_BODY_L = (body, 11)
    F_LABEL = (body_b, 10)
    F_SMALL = (body, 9)
    F_SMALL_B = (body_b, 9)
    F_BTN = (body_b, 11)
    F_MONO = (mono, 9)


# ícone da janela, embutido para não precisar de arquivo extra (feito a partir do icone.png)
ICON_PNG = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAARXElEQVR42t2beXRV1b3HP3ufc+65Q4abQEJABIXIpK1YLM/2YalTn1KrjyFgrRTRV4Q6W63tWvUlsVa0tfVZB1ptBaUiJhAsTiDailqtylKGMilUGQQy3kx3OsPe74/cXAZFgoQSu7POWll3nXvO/n3vb/ju3yDo4tJowdgKA4CVlb4ATQ9aGgRjyzP7q/AFokv7E116cFmVFNWT/X0/nztwWrBUh0M9Qfi3VUPqRzurk/vtu6zKoLpMHQoI8dnClxmCah/g9aFX5J5mDj4vjPkthPEVtOgLRECLYyu+0AiRQOs9CG910ndW1CYalp+47b7mA2U4LAB0WZUhqif7tSN+mFPAcddYMjgTGRyISvChW88Wt4mYSvUE1Scqgww2CygNFIERAT/9seMn/5A02+6Lrrsr1ilLlwHQY8tNsbLSSw697aygmTcHM2fo+uQW5rS+469IfaS3ey0ipT1x7H/9vVpgC5P+Rq46O3iCmJU3yjgtPBT8+Edxr/WanE0/f+5gIIiDC/+/VwUDBXPiflzc0Pi896f4eiOlXREQFrYwMBAIRA9xgBqFJq190trFEqaeHB7m/7bXOLPQKiTtNd0c3FDx607ZDgpAJ0rOsPIZVqDo96uTW9WUukX6fa/ByJNhDCFQuuNlPXEJBAYChaZFJRlg5quFRZP01yLDjXSq9pbg5sp7/jq23DxrHxDEXuHLDFFd7SeG33ZmyCxcuSa1Q52z5zHRoh2ZJ4K4+HyRloWkXTsEhNQvFl/mfy0y1Iw7dRceaA4iG+OpEOtHED6Z0JpmvEH/set3/j+9FiNX2HgovojLRBLXLsVGSL3d7yrRV4ZrP/Zjpxy3yY5BhRYILQEYW2EIKtUQZVyNlT/ox43Pe++7jUaeCH5hhQfwUOSIADu9VnlDw7M+Zm5JHxG6RVCpKKuWmSDaoQXrR/wwcrI4YfMmp7bvyN1/0LYwpe6CrRtGB/nyff+wbFXu40I1oNDoo+RbJIJ27eg3S6bxVXtgy8d+Y2n/TXc1arSQjC03BOgTVZ/zMCL9Hmx7R6W1K40ueHghBC0trbS0tCClPCSxFBm1dLRPs0oSUwliKkGzSuJoDwN5VOKKROBrJX7b+o7CDEd76eBFnZpvdt4UNqwLUAm9PPWhDggLvwu/RiqV5Nxzz8Y0TV566WWCwSBCCLTWn74JNK0qwUCzgDHB4xliFiKALV4zf0tvZ6vbRETamMhujTQ+mqCweCW9XXteqw4a9gXAXIpP1iYrK3yoBMyvbHPrxQ6vVdjC+Ex1NAyD1tZmbr75Zu6++04A7r//Qa677nqi0cJPmINE4GgfQwjuLDibH+SMoreZu4/GaJr9dua2r+H25ldJaQ9bmN0GgkZjC4Pdfrtc7+wRpwb6n1pOuRTVk30pEHruwGlBkH03u02ktCcOpf5aa0zT4oorLsf3fRzH4dprr6a8vJzm5npM09zP3j2tCAqDpcWT+WnBufQ2bHyVxFMJPJXAV0miIsCN0W+wvM+l5EsbV/vdSrQ6zMAXm91GQBSfO6Auv+NzIHOqCzerFKDFoV4shMB1XaqqFmWdoOd5VFTcxsyZVxOL1WFZVtbuE9phTuH5nBUejuO3orXCQGJmLgOJRuN4bYwODWJurwtx8I+CP9Ad5xchQsV2MJwF4LBtyvfJzc2jsrKSefPmEwgE0Frj+z4PPvhbJkwoo6mpjqAVoF2lOS80iCk5X8bz2wlkSPSnOciAMPD8di6IjOCi0BBaVRrj823xMDTjCFYoFGHGjKt44YVlWJaF7/sIIZg/fx5jxoylKdaEMiWTwsNA2ugucgoNTM05JfOf7pkAaK0xDINAIMAll3yPt99eRSAQwHVdwuEwNTVVDBs+HN2e4oHEu+x0arGEjToECBKB0D6nWEXkShuvpwIAoJTCsgKk0w4TJkxiy5atBAIBHMehqKiIJX9exPEl/Vjbsp1JjTW0qBTiEN5dZHQgIkyCwkSjj+qZ84gNzPd9wuEwtbW1XHzxBOrr67MgnFRayqKaKgpD+bzVvo1LG2vwdMdrD8X6jr7ydxMAnREgNzePDRs2MHHiFBKJBJZl4TgOo0d/lflPPk5IGTwf/4AZTUuRwsRH9IhDdbe5WM/zKCzsxWuvvcLUqZdnCZPruowbdwEP/f4hZNxlXnwtt8ZexJTBLrHNLwwAAK7rUlhYTE1NNVdffR2GYWQ5w+WXf58777oT2pL8Mv4W97a8iinDx/y02e1B1nVdCgqKmTPnASor78iyQs/zuPXWm7nxhhuhpY1b2layoG0VpowcUxCOCsvwPI9otIiKinJ+97tHsCwrS5R+c+89XPrdqfjNzcxoXc6KxMZjqglHjWYppcjLK+Caa65lyZI/Z4mSUopH5z7CeeecTzwW43vNz/BeajumDOEfAxCOGgBaa4QQhIIhpk6dxuuvv0EgEMDzPGzb5qnqBYwaOYr6WD0TYzV85NRjCBtfq38PADq1QJomnu9TNmkyGzZuzHKEgoICFj9dzeCBg/iwZQ8TmhbT5McxpcW/suwoj3a+3lSQH8phT2MD4y+exK7du7MgDBw4kEVLqinK68V77TuY3LiYlFboTEJEfJEA6Ex3dV4i86mP5uc5Yzgxv5j3P9jExPFltLW1ZYnSyJGn8mTVE0SweTm+lWmNTyOERUJ5xLWbfdInn92DABCAh87m+GIqgY8mgKRFxYnIAE8WjCcYzefvb73ZEQV8H9M0cRyXc845m0cefRgzqaiK/4PK2IuscnYTV2lMJP5+z47joroNBLM7hHdQlMgIM/K/DnTkBB9uX02DShAQNne3vsna/tfxh/xxTOM5nn1uKVfNmMUfH30EKRWu6/Ld706hrq6OG264nnvMVeRog4i0cfDJEza3Rs/AFAYgmNe+hm1+CzbGEXsLszvKUb5W5Embn+Z/E4QBQrAi9RE70q0UyCDrnDruaFrBz3pfzC6/lR/rV3h07h/pU9KHO++8A9d1cV2X66+/lj17arnrrl9gFBRhqo7CRomZw20F53QorIBnEx+w1YtlT4vH1AQ0mkBHwpEdXkNHnk+7DLMKUdpHaU2etLm95XUebHqRWwovoCJnDORFmD17Nvfdd382feZ5HrNn38H06f9DS6yegGXhaZ8vBYpwtYenEjS6jezwWwl0w6/fTQB01OEa/QQb3AYMEcDUUBYehkBmNxkUJtc0Led7ex5jcuRkrgyfipWXy0033szChVVZtqiU4uGH5zBu3EU0NDUgLZOvB47DkjZSmLzvxtjjtxM4ROb6X+wEBQrFksT7CGHgqRRnhUr5VmgQzSqJmXlNVNosiK9j9O4/siZdS1hYhCMRpk+/kr/85a9YloXneZimycKFf2L06NGoljj3JN5hY2oH0shhcWIzrva6LRbI7ik8KCLSpjq+ke1uHVIG0GgeKDyfPkaENu1gZbx5VIYBwWq3DqVU5sQoKSu7hNWr12Q5Qm5uLjVLFjG0dAhbmndyWewZ3kpspjqxkaAIdBttlt3VphLAoEklKW9+FSksXJWm1CpiafEUimWYJpXI5oMNBBFhZdli0LaJt8cZP34S27Zvz4LQr19fap5eREmvEta0f8yFDU/RpJJYQnYbV5TdWYmNyiCPta/l8bZ3sM08UirO6OAA3ug7nYmREbRrh5hKkNQeXiaWC8DxPIywzbbt2xl/8URisVgWhBEjhlO9+ClChkXCdTCk0XOpsEKTI21mNr7A0va1BM18HJVkgJnHouLJ/KXPZczMPZ0hViE2Bo5WOFphCYNBIp/e0ULeW/0uUyZfSjqdzhKlMWP+k8fnzyOdSmYPWfQUInSgKUgEUkim1NfwG7+NWXlngPZw/RRnBk/gzNBgXJVkl9dOTCXRQL606W8VsjS+gUvUM6x4aRlXTP8BTyx4HMPQuK7L+PH/zQMP3M+sWVcRjfY+rHL8v/QwpNCYSCxh8MPGF5hU+yTrnDosIwxCgEpjIRloFTDS7s9pdn8GWb0wtc+k3FE8nj+O/IIiFjw5n5tuumW/tNrMmT+goqLyE/XHHnca7DzJRWWIxYlNjNkzj6n1i3kmvokGlQJhAhql0/jaAa2QwqLRbaKvmUeJDpET7cW9997D3Xffs19arbz8k/XHHmMCB5qDjyIqQ3go/tS+lifa1zHQzOc4I4ef5Y/h/PBQQLEq/TE3xV5mp9fKh14zIWFiSYP8/N785Cc/oU+fYi6//Pu4rputP9bV1VFTs4jCwmJc1+2Z+YBOjiAz2pAvbRr9JH9LbmWT2whCApIdXiuvJbZQ78fJl3ZHmNMarTW5ufnMmDHz4PXHpsYjMgd59Hv3yLA2naXEASNESOzdtC0MAkaIoDCz9xsI0Bop5WfWH0eMGEFra2u2TN+jABCZhEiLStOcuWIqheN3cIHO5eDj+EliKpW9r1ml8dDoQ9Qfn356MSUlfUilkpk+pR7iAwQCR3vkyABnhgZgiI4JAxNBm05zohkFrQBNiYxwdvgkcoRFZ/eiAt5L7yamUtg+hPapP77yyksUFRV11B9PKmXBgvmMG/edT+1N6hIAu1VDCgYn86QdBaH1ETZBi0wkCAqTJUUTGRM6CbS3/x3aR2sHgDPs/rxcMm3/ZKgweS+1jfPrFhLXLvqA+uOyZc8SCoVwXZdvfONMhgwZxrp164hEwiilDrqzfGmDJtWYJAkgNVpM3lmdBLVniFmILUx9pM1JAkFae5xgRhkTKgWV7gAge7mAznQLZtRWu/vfo1KcFjqRIVYvkpnT3771x2nTrsyU5y1ef/1vbN36AaFQ8KDCKzSGMPQQsxBQ9ffu3NnSoQFjKwxW4qHc1YMCRSP7m7l6p9eGfQTZFoUmJEw2u4081raKssiXYJ8EZ1e+j7B4vu1d1ji1RISV7SlwXZdotDc1NUs466zzKC0dzHPPvYDjuNlWnU83R59iGVGn2CUC7a6rptrXZVV7+wSTOMtCMjr9HPsE8bD7LmFhHXF3hhSCqxpf4Bctb+wTCUQXGIRAo9nutSJFR0ZYf6JHKZc33vg7r732KpFI7kGFJ3P6bNUu37FLCZhRkUo3LgOgbr0wWVnpA2xIp5aPkvH6q/NG9Z4bX6sUWh4pETIQGMJku9fyuZ5hCyP7rE8ruuTkRBAiB6XUZzpAjUYKoa/NO93AT7btSif/DMBKlBSg9dhy8/R/3t3iqORDXw4PFVPCw1SLSmIdYZTU2SZF83Ndh+oSUUrh+/5nCm8iaVYpLgwO9sdEThHKSz46+MPZtbqsyhBUKtk5ZqYpl7sSTf+H1/rxr3uNMwaY+apdO9l01pEmTj/P35EuA0lSexQbYXV/rwslfqKp3kzM1mhB9XqdJUICoSnbIE7cdl9z3ItfWWwViqeKJqkAUse1e8SawDGaFUhpD43ST/Se4A8I9pOO1z6z5B+zaymrloJKtR8TFNUdXjFn88+Xp9MNN58RGW4u63OZKpYh1aQSSESmLCV6rNAi86sbSGIqSZ601NLiS/xzc0dajlN/u7359mo9ttzcd3jqoENTieEVt4Sswl/WuY1c0/CsV5N43/BRIiQsAuJoNbYf2RHc0T5J7SIQ+sLQYP/BXt82j7f74bgNt9sbK8oPnBc6+NhcZqYmNbT8ItvKewAjePyb8Q081LrKfyW1nd2qXfi6J03PCqQwdImM6DF2fz0r73TzmzmngJeuTfqtN4Q3VS7s8tjcgSDsKr22qMjue5Mpgldi2EV4rax29vCB20hTDxmcLJBBSs0CRtolGGYUVDrm+enHHL/pV5HNv9qlqTIEhzE4uffhe7+4ZdCPio8P9vp2QJr/BcaXQfQBwqAEx8wcdIbNk0ToerS/1tXOit1+y7MDN/9q14EyfM7haS0oqz5weFq8NmBWtLPl/NiuEI1WMvn1Dfc2w95qSVeHpw8nlgs9ttzUZVVGT40CuqzK0GPLTU15l+P2/wOpCbjadIoojwAAAABJRU5ErkJggg=="

# ---------- atualização (igual aos outros apps) ----------
APP_VERSION = "1.0.9"
# onde ficam as versões novas (repositório público no GitHub). Vazio = não procura atualização.
UPDATE_BASE = "https://raw.githubusercontent.com/Samufado/fake-voice/main/"
# de onde vem a versão nova: o site, sem cache. Se o site cair, lê o versao.json do GitHub.
VERSAO_SITE = "https://samufado.painel-staff.workers.dev/api/apps/fakevoice/versao"


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def _fetch(url, timeout=8):
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}t={int(time.time())}",   # fura o cache do GitHub
                                 headers={"User-Agent": "FakeVoice-atualizador", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def can_self_update():
    """Só se atualiza quando roda pelo pacote (Abrir Fake Voice.exe), nunca o código-fonte do projeto."""
    return bool(UPDATE_BASE) and getattr(sys, "_fakevoice_pacote", False) and os.access(__file__, os.W_OK)


def install_update():
    """Procura versão nova. Se tiver, baixa, confere e troca o FakeVoice.pyw. Devolve as infos ou None."""
    try:
        info = json.loads(_fetch(VERSAO_SITE).decode("utf-8"))
    except Exception:
        info = json.loads(_fetch(UPDATE_BASE + "versao.json").decode("utf-8"))
    sha = str(info["sha256"]).lower()
    if ver_tuple(info["versao"]) <= ver_tuple(APP_VERSION):
        return None
    skip = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pular_versao.txt")
    if os.path.exists(skip) and open(skip, encoding="utf-8").read().strip().lower() == sha:
        return None                                 # essa versão já deu erro aqui antes
    # cada versão tem um arquivo com nome próprio: nunca vem do cache uma versão misturada com outra
    # o site manda "url" (link preso ao commit); o versao.json antigo manda "arquivo"
    url = info.get("url") or UPDATE_BASE + info.get("arquivo", "FakeVoice.pyw")
    if not url.startswith("https://"):
        raise ValueError("link de atualização inválido")
    data = _fetch(url, timeout=20)
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("o arquivo baixado veio diferente do esperado")
    compile(data, "FakeVoice.pyw", "exec")              # não instala código quebrado
    me = os.path.abspath(__file__)
    shutil.copy2(me, me + ".anterior")           # guarda a versão atual, para voltar se der erro
    with open(me + ".novo", "wb") as f:
        f.write(data)
    os.replace(me + ".novo", me)
    return info


# ---------- guardar no PC (quem abre pelo zip ou pelo Downloads perde o app e tem que extrair de novo) ----------
EXE = "Abrir Fake Voice.exe"


def pasta_pacote():
    """A pasta do "Abrir Fake Voice.exe" (o app fica em arquivos\\app dentro dela)."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def pasta_fixa():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", "Fake Voice")


def guardado():
    return os.path.normcase(pasta_pacote()) == os.path.normcase(pasta_fixa())


def guardar_no_pc(mesa=None):
    """Copia o pacote pra pasta fixa e põe um atalho na Área de Trabalho. Só copia o que é do pacote."""
    de, para = pasta_pacote(), pasta_fixa()
    if not guardado():
        os.makedirs(para, exist_ok=True)
        for nome in os.listdir(de):
            a, b = os.path.join(de, nome), os.path.join(para, nome)
            if nome == "arquivos":
                shutil.copytree(a, b, dirs_exist_ok=True)
            elif nome in (EXE, "LEIA-ME.txt") or re.fullmatch(r"(python\d+|vcruntime140(_1)?)\.dll|python\d+\._pth", nome):
                shutil.copy2(a, b)
    ps = ("$ErrorActionPreference='Stop'; $m=$env:FV_MESA; if(!$m){$m=[Environment]::GetFolderPath('Desktop')}; "
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $m 'Fake Voice.lnk')); "
          "$s.TargetPath=Join-Path $env:FV_PASTA $env:FV_EXE; $s.WorkingDirectory=$env:FV_PASTA; "
          "$s.IconLocation=Join-Path $env:FV_PASTA 'arquivos\\app\\icone.ico'; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True, timeout=40,
                   capture_output=True, creationflags=0x08000000,
                   env={**os.environ, "FV_PASTA": para, "FV_EXE": EXE, "FV_MESA": mesa or ""})


def round_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def hex_rgb(c):
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def mix(c1, c2, t):
    """Mistura duas cores hex (t=0 → c1, t=1 → c2)."""
    a, b = hex_rgb(c1), hex_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


SKY = None  # o fundo (StarField), criado pelo App


def backdrop(c):
    """Pinta o fundo (espaço + vidro) atrás de um widget, para ele parecer recortado no lugar."""
    c.delete("backdrop")
    if SKY is not None and SKY.glow is not None:
        c.create_image(-c.winfo_x(), -c.winfo_y(), image=SKY.glow, anchor="nw", tags="backdrop")
        c.tag_lower("backdrop")


class CText:
    """Texto desenhado direto no fundo (sem caixa por trás). Aceita .config(text=, fg=) como um Label."""

    def __init__(self, canvas, text, fill, font, anchor="nw", wrap=False, tags=("ui",)):
        self.c, self.wrap = canvas, wrap
        self.id = canvas.create_text(0, 0, text=text, fill=fill, font=font, anchor=anchor, tags=tags)

    def config(self, text=None, fg=None):
        kw = {}
        if text is not None:
            kw["text"] = text
        if fg is not None:
            kw["fill"] = fg
        self.c.itemconfig(self.id, **kw)

    def place(self, x, y, width=None):
        """Posiciona e devolve onde o texto termina embaixo."""
        self.c.coords(self.id, x, y)
        if self.wrap and width:
            self.c.itemconfig(self.id, width=width)
        bb = self.c.bbox(self.id)
        return bb[3] if bb else y


class Field(tk.Canvas):
    """Campo de texto arredondado, com borda azul ao focar e botão opcional de mostrar/ocultar."""

    def __init__(self, master, show="", toggle=False, placeholder=""):
        self.h = S(46)
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, bd=0, height=self.h)
        self.focused, self.hidden, self.mask = False, bool(show), show
        self.entry = tk.Entry(self, bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0,
                              font=F_BODY_L, show=show, highlightthickness=0,
                              selectbackground=ACCENT_DIM, selectforeground=TEXT)
        self._ew = self.create_window(S(14), self.h / 2, window=self.entry, anchor="w")
        self.toggle = None
        if toggle:
            self.toggle = tk.Label(self, text="Mostrar", bg=FIELD, fg=MUTED, font=F_SMALL_B, cursor="hand2")
            self._tw = self.create_window(0, self.h / 2, window=self.toggle, anchor="e")
            self.toggle.bind("<Button-1>", self._flip)
            self.toggle.bind("<Enter>", lambda e: self.toggle.config(fg=TEXT))
            self.toggle.bind("<Leave>", lambda e: self.toggle.config(fg=MUTED))
        self.entry.bind("<FocusIn>", lambda e: self._focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._focus(False))
        self.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.bind("<Configure>", lambda e: self._draw())
        self.placeholder, self.ph_on = placeholder, False
        self._show_ph()

    def _show_ph(self):
        if self.placeholder and not self.entry.get():
            self.ph_on = True
            self.entry.config(show="", fg=FAINT)
            self.entry.insert(0, self.placeholder)

    def _focus(self, on):
        if on and self.ph_on:
            self.ph_on = False
            self.entry.delete(0, "end")
            self.entry.config(fg=TEXT, show=self.mask if self.hidden else "")
        elif not on:
            self._show_ph()
        self.focused = on
        self._draw()

    def _flip(self, _e=None):
        self.hidden = not self.hidden
        if not self.ph_on:
            self.entry.config(show=self.mask if self.hidden else "")
        self.toggle.config(text="Mostrar" if self.hidden else "Ocultar")
        self._draw()

    def _draw(self):
        w = self.winfo_width()
        self.delete("bg")
        round_rect(self, 1, 1, w - 1, self.h - 1, S(10), fill=FIELD,
                   outline=ACCENT if self.focused else LINE, width=2 if self.focused else 1, tags="bg")
        self.tag_lower("bg")
        backdrop(self)
        right = S(14)
        if self.toggle:
            self.coords(self._tw, w - S(14), self.h / 2)
            right += self.toggle.winfo_reqwidth() + S(12)
        self.itemconfig(self._ew, width=max(1, w - S(14) - right))

    def get(self):
        return "" if self.ph_on else self.entry.get()

    def set(self, text):
        self.ph_on = False
        self.entry.config(fg=TEXT, show=self.mask if self.hidden else "")
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        if not text and self.focus_get() is not self.entry:
            self._show_ph()


class Button(tk.Canvas):
    """Botão arredondado. kind: 'primary' (azul cheio) ou 'danger' (contorno vermelho, fundo vazado)."""

    STYLES = {
        "primary": dict(fill=ACCENT, hover=ACCENT_HOVER, outline=ACCENT, fg="white"),
        "danger": dict(fill="", hover=RED_TINT, outline=RED, fg=RED),
        "ghost": dict(fill="", hover=FIELD, outline=LINE, fg=TEXT),
    }

    def __init__(self, master, text, command, kind="primary"):
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         height=S(48), takefocus=1, cursor="hand2")
        self.text, self.command, self.st = text, command, self.STYLES[kind]
        self.enabled, self.hover, self.has_focus = True, False, False
        for ev, fn in (("<Enter>", lambda e: self._set("hover", True)),
                       ("<Leave>", lambda e: self._set("hover", False)),
                       ("<FocusIn>", lambda e: self._set("has_focus", True)),
                       ("<FocusOut>", lambda e: self._set("has_focus", False)),
                       ("<Button-1>", self._click), ("<Return>", self._click), ("<space>", self._click),
                       ("<Configure>", lambda e: self._draw())):
            self.bind(ev, fn)

    def _set(self, attr, val):
        setattr(self, attr, val)
        self._draw()

    def _click(self, _e=None):
        if self.enabled:
            self.command()

    def set_enabled(self, on):
        self.enabled = on
        self.config(cursor="hand2" if on else "arrow", takefocus=1 if on else 0)
        self._draw()

    def set_label(self, text, kind=None, enabled=True):
        self.text = text
        if kind:
            self.st = self.STYLES[kind]
        self.set_enabled(enabled)

    def _draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("all")
        if self.enabled:
            fill = self.st["hover"] if self.hover else self.st["fill"]
            outline, fg = self.st["outline"], self.st["fg"]
        else:
            fill, outline, fg = "", LINE, FAINT
        backdrop(self)
        if self.has_focus and self.enabled:
            round_rect(self, 1, 1, w - 1, h - 1, S(14), fill="", outline=TEXT, width=2)
        round_rect(self, S(4), S(4), w - S(4), h - S(4), S(11), fill=fill, outline=outline, width=2)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=F_BTN)


class Escolha(tk.Canvas):
    """Botõezinhos lado a lado, um marcado. itens: [(chave, nome)]. Mouse, ou setas com o foco nele."""

    def __init__(self, master, itens, atual, command):
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, bd=0, height=S(28), takefocus=1)
        self.itens, self.atual, self.command = itens, atual, command
        self.enabled, self.has_focus = True, False
        f = tkfont.Font(font=F_SMALL_B)
        self.larg = [f.measure(nome) + S(22) for _k, nome in itens]
        self.total = sum(self.larg) + S(2)
        for ev, fn in (("<Button-1>", self._click), ("<Configure>", lambda e: self._draw()),
                       ("<Left>", lambda e: self._andar(-1)), ("<Right>", lambda e: self._andar(1)),
                       ("<FocusIn>", lambda e: self._foco(True)), ("<FocusOut>", lambda e: self._foco(False))):
            self.bind(ev, fn)

    def _foco(self, on):
        self.has_focus = on
        self._draw()

    def _click(self, e):
        x = S(1)
        for (chave, _nome), w in zip(self.itens, self.larg):
            if x <= e.x < x + w:
                return self._pedir(chave)
            x += w

    def _andar(self, passo):
        chaves = [k for k, _n in self.itens]
        self._pedir(chaves[(chaves.index(self.atual) + passo) % len(chaves)])

    def _pedir(self, chave):
        if self.enabled and chave != self.atual and self.command(chave):     # o command devolve se aceitou
            self.atual = chave
            self._draw()

    def set_enabled(self, on):
        self.enabled = on
        self.config(takefocus=1 if on else 0)
        self._draw()

    def _draw(self):
        self.delete("all")
        backdrop(self)
        h = self.winfo_height()
        round_rect(self, 1, 1, self.total - 1, h - 1, S(9), fill=FIELD, outline=TEXT if self.has_focus else LINE)
        self.config(cursor="hand2" if self.enabled else "arrow")
        x = S(1)
        for (chave, nome), w in zip(self.itens, self.larg):
            on = chave == self.atual
            if on:
                round_rect(self, x + S(2), S(3), x + w - S(2), h - S(3), S(7),
                           fill=ACCENT if self.enabled else ACCENT_DIM, outline="")
            self.create_text(x + w / 2, h / 2, text=nome, font=F_SMALL_B,
                             fill="white" if on else MUTED if self.enabled else FAINT)
            x += w


class StarField(tk.Canvas):
    """Fundo animado: espaço preto com estrelas em 3 profundidades, um sopro de nebulosa,
    estrela cadente de vez em quando e painéis de vidro fosco (os cartões) por cima."""

    FPS = 30
    # (velocidade px/quadro a 96 dpi, raio, cores, estrelas por 100 mil px²)
    LAYERS = (
        (0.05, 0.6, ("#262830", "#1f2128", "#22252e"), 24),
        (0.14, 0.9, ("#6b707c", "#858a96", "#5c6688"), 9),
        (0.32, 1.25, ("#e9ebf0", "#ffffff", "#c4cdf0"), 2.5),
    )
    # nebulosa: (centro x, centro y, raio — fração da janela, cor). Só um sopro: o fundo é preto.
    BLOBS = ((0.95, 0.0, 0.5, (34, 8, 22)),
             (0.0, 0.75, 0.4, (13, 5, 10)))

    def __init__(self, master):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0)
        import random
        self.rnd = random.Random()
        self.stars = []          # [id, x, y, camada, raio, atrás_do_vidro]
        self.w = self.h = 0
        self.glow = None
        self.panels = []         # cartões de vidro: (x1, y1, x2, y2, raio)
        self._glow_key = None
        self._glow_job = None
        self._glow_cache = {}    # (tamanho, cartões) -> imagem pronta: trocar de tela não regera
        self._base_cache = {}    # nebulosa sem os cartões, por tamanho (guarda alguns: janela normal e cheia)
        self._last_change = 0.0
        self.listeners = []      # widgets que redesenham quando o fundo muda
        self.meteor = None
        self.next_meteor = time.time() + self.rnd.uniform(4, 8)
        self.bind("<Configure>", self._resize)
        self.after(1000 // self.FPS, self._tick)

    # --- tamanho e painéis ---
    def _resize(self, e):
        self.w, self.h = e.width, e.height
        self._populate()

    def set_panels(self, panels):
        """Chamado pelo layout. Regera o fundo quando o tamanho ou os cartões mudam."""
        self.panels = panels
        self.delete("panel")
        for x1, y1, x2, y2, r in panels:
            round_rect(self, x1, y1, x2, y2, r, fill="", outline=GLASS_LINE, tags="panel")
        self._restack()
        key = (self.w, self.h, tuple(panels))
        if key == self._glow_key:
            return
        if self._glow_job:
            self.after_cancel(self._glow_job)
            self._glow_job = None
        if key in self._glow_cache:
            self._show_glow(key)
            return
        # mudança de uma vez só (maximizar, restaurar, trocar de tela): o fundo novo sai junto com o resto,
        # sem mostrar nem um quadro com o fundo velho desalinhado. Arrastando a borda, chegam vários
        # seguidos: aí espera a pessoa parar um instante para não travar o arrasto.
        now = time.time()
        single = now - self._last_change > 0.25
        self._last_change = now
        if self.glow is None or single:
            self._make_glow()
        else:
            self._glow_job = self.after(40, self._make_glow)

    def _restack(self):
        self.tag_lower("glow")
        self.tag_raise("panel")
        self.tag_raise("ui")

    def _populate(self):
        area = self.w * self.h / 100000
        for li, (_sp, r, colors, dens) in enumerate(self.LAYERS):
            have = sum(1 for s in self.stars if s[3] == li)
            for _ in range(int(area * dens) - have):
                x, y = self.rnd.uniform(0, self.w), self.rnd.uniform(0, self.h)
                rr = r * SCALE
                sid = self.create_oval(x - rr, y - rr, x + rr, y + rr, fill=self.rnd.choice(colors),
                                       outline="", tags=("star", f"L{li}"))
                self.stars.append([sid, x, y, li, rr, None])
        self._restack()

    def _behind_glass(self, x, y):
        for x1, y1, x2, y2, _r in self.panels:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return True
        return False

    # --- fundo: nebulosa + vidro, gerado em meia resolução e ampliado 2x ---
    # o fundo é um degradê bem suave: calcular 1 a cada 4 pixels e ampliar fica igual e é ~4x mais rápido
    GLOW_STEP = 4

    def _nebula(self, gw, gh):
        """Nebulosa em baixa resolução (só depende do tamanho, fica guardada)."""
        import math
        if (gw, gh) in self._base_cache:
            return self._base_cache[(gw, gh)]
        br, bg_, bb = hex_rgb(BG)
        rows = [[(br, bg_, bb)] * gw for _ in range(gh)]
        for bx, by, brad, (cr, cg, cb) in self.BLOBS:
            rad = brad * max(gw, gh)
            gx = [math.exp(-((x - bx * gw) / rad) ** 2 * 3.0) for x in range(gw)]
            gy = [math.exp(-((y - by * gh) / rad) ** 2 * 3.0) for y in range(gh)]
            for y in range(gh):
                ky = gy[y]
                if ky < 0.002:
                    continue
                row = rows[y]
                rows[y] = [(r + cr * k, g + cg * k, b + cb * k) if (k := gx[x] * ky) >= 0.002 else (r, g, b)
                           for x, (r, g, b) in enumerate(row)]
        rows = [bytes(int(c) for p in row for c in p) for row in rows]   # RGB pronto, 3 bytes por pixel
        if len(self._base_cache) >= 4:
            self._base_cache.clear()
        self._base_cache[(gw, gh)] = rows
        return rows

    def _make_glow(self):
        import math
        self._glow_job = None
        w, h = max(2, self.w), max(2, self.h)
        key = (self.w, self.h, tuple(self.panels))
        st = self.GLOW_STEP
        gw, gh = w // st + 1, h // st + 1
        px = list(self._nebula(gw, gh))   # só as linhas que os cartões tocam viram cópia editável
        # vidro: mistura a cor do vidro por cima do que está atrás, com borda suave
        gr, gg, gb = hex_rgb(GLASS)
        A = GLASS_ALPHA
        for x1, y1, x2, y2, rad in self.panels:
            x1, y1, x2, y2, rad = x1 / st, y1 / st, x2 / st, y2 / st, rad / st
            cx, cy, hx, hy = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2 - rad, (y2 - y1) / 2 - rad
            xs = range(max(0, int(x1) - 1), min(gw, int(x2) + 2))
            for y in range(max(0, int(y1) - 1), min(gh, int(y2) + 2)):
                qy = abs(y + 0.5 - cy) - hy
                row = px[y]
                if not isinstance(row, bytearray):
                    row = px[y] = bytearray(row)
                for x in xs:
                    qx = abs(x + 0.5 - cx) - hx
                    if qx <= 0 and qy <= 0:      # miolo do cartão: cobertura total, sem conta de borda
                        a = A
                    else:
                        d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rad
                        cov = 0.5 - d
                        if cov <= 0:
                            continue
                        a = A * (cov if cov < 1 else 1)
                    i = 3 * x
                    r, g, b = row[i], row[i + 1], row[i + 2]
                    row[i], row[i + 1], row[i + 2] = (int(r + (gr - r) * a), int(g + (gg - g) * a),
                                                      int(b + (gb - b) * a))
        # imagem PPM binária: o Tk carrega bem mais rápido do que a lista de cores em texto
        img = tk.PhotoImage(data=b"P6 %d %d 255\n" % (gw, gh) + b"".join(px), format="PPM")
        if len(self._glow_cache) > 8:
            self._glow_cache.clear()
        self._glow_cache[key] = img.zoom(st)
        self._show_glow(key)

    def _show_glow(self, key):
        self._glow_key = key
        self.glow = self._glow_cache[key]
        if self.find_withtag("glow"):
            self.itemconfig("glow", image=self.glow)
        else:
            self.create_image(0, 0, image=self.glow, anchor="nw", tags="glow")
        self._restack()
        for wdg in self.listeners:
            try:
                wdg._draw()
            except tk.TclError:
                pass

    # --- animação ---
    def _tick(self):
        try:
            sc = SCALE
            if not hasattr(self, "_acc"):
                self._acc = [[0.0, 0.0] for _ in self.LAYERS]
            for li, layer in enumerate(self.LAYERS):
                acc = self._acc[li]
                acc[0] += layer[0] * sc
                acc[1] += layer[0] * sc * 0.18
                dx, dy = int(acc[0]), int(acc[1])
                if not dx and not dy:
                    continue                      # ainda não andou um pixel: nada a redesenhar
                acc[0] -= dx
                acc[1] -= dy
                self.move(f"L{li}", -dx, dy)
                for st in self.stars:
                    if st[3] != li:
                        continue
                    sid, x, y, _li, rr, behind = st
                    x -= dx
                    y += dy
                    if x < -4 or y > self.h + 4:
                        if x < -4:
                            x, y = self.w + 4, self.rnd.uniform(0, self.h)
                        else:
                            x, y = self.rnd.uniform(0, self.w), -4
                        self.coords(sid, x - rr, y - rr, x + rr, y + rr)
                    st[1], st[2] = x, y
                    now_behind = self._behind_glass(x, y)
                    if now_behind != behind:
                        st[5] = now_behind
                        col = self.rnd.choice(layer[2])
                        self.itemconfig(sid, fill=mix(col, GLASS, GLASS_ALPHA) if now_behind else col)
            # cintilar (só as que estão no espaço aberto), umas poucas por segundo
            if self.stars and self.rnd.random() < 0.6:
                st = self.rnd.choice(self.stars)
                if not st[5]:
                    self.itemconfig(st[0], fill=self.rnd.choice(self.LAYERS[st[3]][2]))
            self._meteor_step()
        except tk.TclError:
            return
        self.after(1000 // self.FPS, self._tick)

    METEOR_LOOK = (("#2b2e38", 9, 1), ("#8a93b0", 5, 1.4), ("#f2f4fa", 2, 1.8))

    def _meteor_step(self):
        now = time.time()
        if self.meteor is None:
            if now >= self.next_meteor and self.w > 0:
                x = self.rnd.uniform(self.w * 0.35, self.w * 1.05)
                y = self.rnd.uniform(-S(20), self.h * 0.35)
                self.meteor = dict(x=x, y=y, t=0, life=self.rnd.randint(22, 32),
                                   dx=-S(self.rnd.uniform(9, 12)), dy=S(self.rnd.uniform(3.5, 5)))
                # as 3 linhas são criadas uma vez e só mudam de lugar a cada quadro
                if not self.find_withtag("meteor"):
                    for _col, _l, width in self.METEOR_LOOK:
                        self.create_line(0, 0, 0, 0, width=S(width), capstyle="round", tags="meteor",
                                         state="hidden")
                    self.tag_lower("meteor", "panel") if self.find_withtag("panel") else None
            return
        m = self.meteor
        m["t"] += 1
        if m["t"] > m["life"]:
            self.itemconfig("meteor", state="hidden")
            self.meteor = None
            self.next_meteor = now + self.rnd.uniform(9, 18)
            return
        m["x"] += m["dx"]
        m["y"] += m["dy"]
        fade = min(1, m["t"] / 6, (m["life"] - m["t"]) / 8)
        if self._behind_glass(m["x"], m["y"]):
            fade *= 1 - GLASS_ALPHA          # atrás do vidro, fica apagada
        for lid, (col, length, _w) in zip(self.find_withtag("meteor"), self.METEOR_LOOK):
            self.coords(lid, m["x"] - m["dx"] * length * 0.9, m["y"] - m["dy"] * length * 0.9, m["x"], m["y"])
            self.itemconfig(lid, fill=mix(BG, col, fade), state="normal")


def style_titlebar(win, repaint=False):
    """Barra de título escura. Windows 11: pinta com as cores do app. Windows 10: só dá pra ligar o
    modo escuro, e ele só aparece depois que o Windows redesenha a moldura (repaint=True)."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def dwm(attr, value):
            v = ctypes.c_int(value)
            return dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0

        def colorref(c):
            r, g, b = hex_rgb(c)
            return r | (g << 8) | (b << 16)

        if not dwm(20, 1):          # modo escuro (Windows 10 2004+ e 11)
            dwm(19, 1)              # o mesmo, no Windows 10 mais antigo (1809–1909)
        dwm(35, colorref(BG))       # cor da barra (só Windows 11)
        dwm(36, colorref(MUTED))    # cor do texto do título (só Windows 11)
        dwm(34, colorref(LINE))     # cor da borda da janela (só Windows 11)
        if repaint and sys.getwindowsversion().build < 22000:
            # Windows 10: força o redesenho da moldura, senão a barra continua branca
            flags = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020   # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, flags)
            w, h = win.winfo_width(), win.winfo_height()
            win.geometry(f"{w + 1}x{h}")
            win.update_idletasks()
            win.geometry(f"{w}x{h}")
    except Exception:
        pass


# ---------- dados salvos no PC ----------
APP_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Fake Voice")


# ---------- key (igual aos outros apps) ----------
# O servidor (Site Samufado, /api/fakevoice/licenca e /ping) prende cada key no 1º PC que ativar e devolve um token
# ASSINADO. Aqui só tem a chave pública: dá pra conferir o token, mas não dá pra fabricar um. O token só vale
# neste PC (leva o HWID), só no Fake Voice (p = "fakevoice") e por 3 dias sem internet. As keys começam com FAKE-.
LIC_SERVIDOR = "https://samufado.painel-staff.workers.dev/api/fakevoice/licenca"
LIC_PING = "https://samufado.painel-staff.workers.dev/api/fakevoice/ping"
LIC_EXEMPLO = "FAKE-XXXXX-XXXXX-XXXXX-XXXXX"
# chave pública ECDSA P-256: a mesma dos outros apps
LIC_CHAVE_PUBLICA = ("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEeKBQIIi4z2nyTILNZ9xwEljohSFXfn7lrMWJ5GGi9/+qvr3Yj2lrSdbgMlj/"
                     "yYG7c80xEDVmejNa/bsid7Bsug==")
# PCs do Samufado (mesma lista do Comum\AppInfo.cs): o Perfil mostra o selo "Dono"
DONO_HWIDS = {"9a782e75aaac90bb936ba24926fdf903276ce178bf9810df7c8e8f3c23cf3a2e"}

# curva P-256 (conferir a assinatura sem biblioteca de fora)
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_A = _P - 3
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
      0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _ec_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    (x1, y1), (x2, y2) = p1, p2
    if x1 == x2:
        if (y1 + y2) % _P == 0:
            return None
        m = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        m = (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (m * m - x1 - x2) % _P
    return x3, (m * (x1 - x3) - y1) % _P


def _ec_mul(k, pt):
    r = None
    while k:
        if k & 1:
            r = _ec_add(r, pt)
        pt = _ec_add(pt, pt)
        k >>= 1
    return r


def _b64u(s):
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def ecdsa_ok(corpo, sig):
    """Confere assinatura ECDSA P-256 / SHA-256 (formato r||s, 64 bytes) com a chave pública do servidor."""
    try:
        der = base64.b64decode(LIC_CHAVE_PUBLICA)
        q = (int.from_bytes(der[-64:-32], "big"), int.from_bytes(der[-32:], "big"))
        if len(sig) != 64:
            return False
        r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
        if not (0 < r < _N and 0 < s < _N):
            return False
        z = int.from_bytes(hashlib.sha256(corpo).digest(), "big")
        w = pow(s, -1, _N)
        pt = _ec_add(_ec_mul(z * w % _N, _G), _ec_mul(r * w % _N, q))
        return pt is not None and pt[0] % _N == r
    except Exception:
        return False


_HWID = None


def lic_hwid():
    """Mesmo cálculo dos outros apps: o painel reconhece o PC do dono em todos."""
    global _HWID
    if _HWID:
        return _HWID
    import ctypes
    import winreg
    guid, serial, cpu = "", 0, ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid = winreg.QueryValueEx(k, "MachineGuid")[0] or ""
    except OSError:
        pass
    try:
        raiz = os.path.splitdrive(os.environ.get("SystemRoot", "C:\\Windows"))[0] + "\\"
        n = ctypes.c_uint32(0)
        ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(raiz), None, 0, ctypes.byref(n),
                                                      None, None, None, 0)
        serial = n.value
    except Exception:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0] or ""
    except OSError:
        pass
    _HWID = hashlib.sha256(f"mira-hwid|{guid}|{serial:08X}|{cpu.strip()}".encode("utf-8")).hexdigest()
    return _HWID


class Licenca:
    """Key do Fake Voice (porte do Licenca.cs do Otimizador). Estado guardado em licenca.json na pasta do Fake Voice."""
    atual = None              # dados do token válido agora (None = precisa ativar/checar)
    ping_recusado = False     # servidor recusou o "vivo": confere já
    OK, RECUSADA, SEM_CONEXAO = "ok", "recusada", "sem_conexao"

    @staticmethod
    def _arquivo():
        return os.path.join(APP_DIR, "licenca.json")

    @classmethod
    def ler(cls):
        try:
            with open(cls._arquivo(), encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else None
        except (OSError, ValueError):
            return None

    @classmethod
    def gravar(cls, d):
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(cls._arquivo(), "w", encoding="utf-8") as f:
                json.dump(d, f)
        except OSError:
            pass

    @classmethod
    def key_salva(cls):
        k = (cls.ler() or {}).get("key") or ""
        return k or None

    @classmethod
    def perfil_salvo(cls):
        return (cls.ler() or {}).get("perfil")

    @classmethod
    def ultima_checagem(cls):
        c = (cls.ler() or {}).get("checado") or 0
        return c / 1000 if c > 0 else None

    @staticmethod
    def conferir(token, agora):
        """Devolve (dados, motivo). dados=None quando o token não vale."""
        try:
            partes = token.split(".")
            if len(partes) != 2:
                return None, "formato"
            if not ecdsa_ok(partes[0].encode("ascii"), _b64u(partes[1])):
                return None, "assinatura"
            d = json.loads(_b64u(partes[0]).decode("utf-8"))
            if d.get("p") != "fakevoice":
                return None, "produto"                       # token de outro app
            if d.get("h") != lic_hwid():
                return None, "pc"                            # token de outro PC
            if agora > d.get("ate", 0):
                return None, "offline"                       # passou do tempo offline
            if d.get("exp", 0) and agora > d["exp"]:
                return None, "vencida"
            if agora < d.get("em", 0) - 3_600_000:
                return None, "relogio"                       # relógio atrasado de propósito
            return d, ""
        except Exception as e:
            return None, f"erro: {e}"

    @classmethod
    def carregar_local(cls):
        cls.atual = None
        s = cls.ler()
        if not s or not s.get("token"):
            return False
        agora = int(time.time() * 1000)
        if s.get("visto", 0) > 0 and agora < s["visto"] - 3_600_000:
            return False                                     # relógio voltou: pede checagem online
        d, _m = cls.conferir(s["token"], agora)
        if d is None:
            return False
        cls.atual = d
        if agora > s.get("visto", 0):
            s["visto"] = agora
            cls.gravar(s)
        return True

    @staticmethod
    def _post(url, corpo, timeout):
        req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": f"FakeVoice/{APP_VERSION}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    @classmethod
    def ativar(cls, key):
        """Ativa (ou re-checa) a key. Devolve (status, mensagem)."""
        key = key.strip()
        try:
            code, raw = cls._post(LIC_SERVIDOR, {"key": key, "hwid": lic_hwid(), "versao": APP_VERSION}, 15)
        except Exception as e:
            log_fv(f"Licença: {e}")
            return cls.SEM_CONEXAO, "Sem conexão com o servidor de keys. Confira a internet."
        try:
            j = json.loads(raw.decode("utf-8"))
        except Exception:
            j = {}
        if j.get("ok") and j.get("token"):
            agora = int(time.time() * 1000)
            d, motivo = cls.conferir(j["token"], agora)
            if d is None:
                log_fv(f"Licença: token recusado ({motivo}).")
                txt = ("O relógio do Windows está diferente do servidor. Ligue \"Definir horário automaticamente\" "
                       "e confira o fuso.") if motivo in ("relogio", "offline", "vencida") \
                    else "O servidor respondeu algo inválido. Atualize o Fake Voice."
                return cls.RECUSADA, f"{txt} (código: {motivo})"
            s = cls.ler() or {}
            s["perfil"] = j.get("perfil") or (s.get("perfil") if s.get("key") == key else None)
            s.update(key=key, token=j["token"], visto=max(s.get("visto", 0), agora), checado=agora)
            cls.gravar(s)
            cls.atual = d
            return cls.OK, ""
        # Só o NOSSO servidor recusa key, e sempre manda o campo "erro". 429, 5xx ou resposta sem "erro"
        # (ex.: 402 da Vercel com a conta pausada, 15/12/2026) = "sem conexão": não derruba quem já tem licença.
        if code == 429 or code >= 500 or not j.get("erro"):
            return cls.SEM_CONEXAO, j.get("msg") or "Servidor de keys fora do ar. Tente de novo em instantes."
        return cls.RECUSADA, j.get("msg") or "Key recusada."

    @classmethod
    def revalidar(cls):
        """Checagem de fundo. Só apaga a licença se o servidor disser NÃO com todas as letras."""
        k = cls.key_salva()
        if not k:
            cls.atual = None
            return cls.RECUSADA, "Sem key."
        st, msg = cls.ativar(k)
        if st == cls.RECUSADA:
            cls.atual = None
            s = cls.ler()
            if s:
                s["token"] = ""                              # a key fica salva pra não ter que colar de novo
                cls.gravar(s)
        elif st == cls.SEM_CONEXAO:
            cls.carregar_local()                             # continua valendo até o "ate" do token
        return st, msg

    @classmethod
    def ping(cls, evento, timeout=8):
        """Avisa o servidor: "abriu", "vivo" ou "fechou". Nunca trava nem dá erro."""
        k = cls.key_salva()
        if not k or cls.atual is None:
            return
        try:
            code, _raw = cls._post(LIC_PING, {"key": k, "hwid": lic_hwid(), "evento": evento,
                                              "versao": APP_VERSION}, timeout)
            if code == 403:
                cls.ping_recusado = True                     # key apagada, banida ou de outro PC
        except Exception:
            pass


def log_fv(msg):
    """Log simples em texto (igual ao log.txt dos outros apps)."""
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(os.path.join(APP_DIR, "log.txt"), "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


# ---------- o que é só do Fake Voice ----------
OPCOES = (
    ("Ligar sozinho", "Abre o Discord escolhido já com o painel rosa. Deixe o Fake Voice aberto enquanto usar: "
     "se ele fechar, o Discord fecha junto."),
    ("Copiar script", "No Discord Canary, ou em discord.com no navegador, aperte Ctrl + Shift + I, clique em "
     "Console, cole e aperte Enter. Se o console barrar a colagem, siga o que ele pedir."),
)
DEPOIS = ("Entre na call e use as chaves do painel rosa, ou F8 (mute) e F9 (deafen) com o Discord na frente. "
          "Se ele pedir, mute e desmute uma vez. Pra desligar, clique no X do painel ou reinicie o Discord.")
ESTADOS = {"desligado": "Desligado", "abrindo": "Abrindo o Discord…", "ligado": "Ligado"}
AVISOS = (
    "O microfone NÃO é desligado. Considere que sua voz ainda pode sair.",
    "Modificar o Discord é contra os Termos e pode dar ban na conta. Ligar sozinho tem mais risco que copiar.",
)
DICAS = {"desligado": "Escolha um dos dois jeitos abaixo.", "abrindo": "Pode levar alguns segundos.",
         "ligado": "Painel ligado. Deixe o Fake Voice aberto."}


# A aba saiu do ar na 1.0.8 (a conta do teste caiu) e voltou na 1.0.9, a pedido do Samufado. False esconde de novo.
INS_NO_AR = True
# aba Insígnias: a situação de cada fase e a cor da luz
INS_ESTADOS = {"parado": ("Parado", FAINT), "abrindo": ("Abrindo o Discord…", YELLOW), "procurando": ("Preparando…", YELLOW),
               "rodando": ("Jogando", GREEN), "fim": ("Terminou", GREEN), "erro": ("Parou", YELLOW)}
INS_ATIVAS = ("abrindo", "procurando", "rodando")
INS_DICA = "Escolha o Discord e clique em Começar."
INS_MODOS = (("variedade", "Variedade"), ("tempo", "Tempo de jogo"))
INS_TEXTO = {"variedade": (
             "Mostra 100 jogos diferentes no seu perfil, um por minuto, pra tentar ganhar a insígnia de variedade de jogos. "
             "Leva cerca de 1h40."),
             "tempo": "Mostra um jogo só no seu perfil e soma o tempo que passar de verdade, pra tentar ganhar a insígnia de "
                      "tempo de jogo. Pare quando quiser."}
INS_CONFIG = ("Configurações > Dados e privacidade > “Utilizar dados para personalizar minha experiência no Discord”. "
              "Com essa opção desligada, os jogos não contam.")
INS_ANTES = ("Feche os jogos abertos. Enquanto roda, seus amigos veem os jogos passando no seu perfil. "
             "Deixe o Fake Voice e o Discord abertos: se parar no meio, dá pra continuar de onde estava até fechar o Fake Voice.")
INS_AVISOS = (
    "Simular jogos é contra os Termos do Discord e pode dar ban. Teste primeiro em uma conta secundária.",
    "Não é garantido: o Discord ainda não liberou essas insígnias pra todo mundo, e podem levar 24 horas ou mais pra aparecer.",
)


def _ler_js(nome):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), nome), encoding="utf-8") as f:
        return f.read()


def ler_script():
    return SCRIPT_JS if SCRIPT_JS is not None else _ler_js("fakevoice.js")


def ler_insignias():
    return INSIGNIAS_JS if INSIGNIAS_JS is not None else _ler_js("insignias.js")


# ---------- ligar sozinho ----------
def programas_abertos():
    """O caminho de cada programa aberto (os que o Windows deixa ver)."""
    k, ids, n = ctypes.WinDLL("kernel32"), (ctypes.c_uint32 * 8192)(), ctypes.c_uint32()
    k.OpenProcess.restype = ctypes.c_void_p
    if not k.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(n)):
        return []
    saiu = []
    for pid in ids[:n.value // 4]:
        h = k.OpenProcess(0x1000, False, pid)          # só consultar
        if h:
            nome, tam = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
            if k.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, nome, ctypes.byref(tam)):
                saiu.append(nome.value)
            k.CloseHandle(ctypes.c_void_p(h))
    return saiu


class Discord:
    """Um dos Discords que existem pra PC. Cada um tem pasta, programa e endereço próprios."""

    def __init__(self, chave, rotulo, nome, pasta, sub):
        self.chave, self.rotulo, self.nome = chave, rotulo, nome
        self.pasta, self.exe = pasta, pasta + ".exe"
        self.sites = tuple(f"https://{sub}{d}/" for d in ("discord.com", "discordapp.com"))   # o normal usa os dois

    def achar(self):
        """O programa instalado mais novo, ou None."""
        base = os.path.join(os.environ.get("LOCALAPPDATA") or "", self.pasta)
        try:
            pastas = [p for p in os.listdir(base) if re.fullmatch(r"app-\d+(\.\d+)+", p)]
        except OSError:
            return None
        pastas.sort(key=lambda p: ver_tuple(p[4:]), reverse=True)
        return next((e for e in (os.path.join(base, p, self.exe) for p in pastas) if os.path.isfile(e)), None)

    # O Phoenix é o Discord novo: um programa sem página web, onde nenhum script roda. Ele fica instalado junto do
    # clássico (pastas phoenix-2.x e app-1.x), com o mesmo nome de programa. O Fake Voice abre sempre o clássico.
    def phoenix_instalado(self):
        try:
            return any(p.startswith("phoenix-") for p in os.listdir(
                os.path.join(os.environ.get("LOCALAPPDATA") or "", self.pasta)))
        except OSError:
            return False

    def phoenix_aberto(self):
        fim = re.compile(rf"\\{self.pasta}\\phoenix-[\d.]+\\{re.escape(self.exe)}$", re.I)
        return any(fim.search(c) for c in programas_abertos())

    def aberto(self):
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {self.exe}", "/NH", "/FO", "CSV"], capture_output=True,
                           stdin=subprocess.DEVNULL, creationflags=0x08000000, timeout=15)
        return self.exe.lower().encode() in r.stdout.lower()

    def fechar(self):
        """Fecha ele (a pessoa já confirmou). Dois iguais ao mesmo tempo não dá: o novo só chamaria o antigo."""
        fim = time.time() + 12
        while self.aberto():
            if time.time() > fim:
                raise RuntimeError(f"Não consegui fechar o {self.nome}. Feche ele e tente de novo.")
            subprocess.run(["taskkill", "/IM", self.exe, "/T", "/F"], capture_output=True, stdin=subprocess.DEVNULL,
                           creationflags=0x08000000, timeout=15)
            time.sleep(0.4)


DISCORDS = {d.chave: d for d in (Discord("normal", "Normal", "Discord", "Discord", ""),
                                 Discord("ptb", "PTB", "Discord PTB", "DiscordPTB", "ptb."),
                                 Discord("canary", "Canary", "Discord Canary", "DiscordCanary", "canary."))}


def ler_escolha():
    """O Discord escolhido da última vez. Sem escolha: o Canary, se tiver (era o único antes), senão o que achar."""
    try:
        with open(os.path.join(APP_DIR, "discord.txt"), encoding="utf-8") as f:
            d = DISCORDS.get(f.read().strip())
        if d and d.achar():
            return d.chave
    except (OSError, ValueError):
        pass
    return next((k for k in ("canary", "normal", "ptb") if DISCORDS[k].achar()), "normal")


def gravar_escolha(chave):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(os.path.join(APP_DIR, "discord.txt"), "w", encoding="utf-8") as f:
            f.write(chave)
    except OSError as e:
        log_fv(f"Não deu pra guardar a escolha do Discord: {e}")


class Automatico(threading.Thread):
    """Abre o Discord escolhido e põe nele o painel (voz) e/ou as insígnias (ins), sem console.

    A conversa é por dois canais (pipes) que só este processo e o Discord têm: nenhuma porta fica aberta no PC.
    Não muda arquivo do Discord e não lê o token. Quando o canal fecha, o Discord fecha junto.
    """
    EXTRA = ()          # só os testes usam
    PAINEL = '!!document.getElementById("fv-control-panel")'

    def __init__(self, discord, avisar):
        super().__init__(daemon=True)
        self.discord, self.avisar = discord, avisar     # avisar(tipo, dado): "abrindo", "ligado", "fim" (texto) ou "ins" (dict)
        self.js = self.ins_js = None
        self.voz = self.ins = False             # o que a pessoa quer ligado
        self.repor = False                      # pediram o painel de novo (fecharam no X)
        self.ins_feitos = {}                    # jogos que já contaram: {"conta", "ids", "min", "modo"}
        self._ins_na_pagina = False
        self.acorda = threading.Event()
        self.cv = threading.Condition()
        self.respostas, self.vivo, self.n = {}, True, 0
        self.w = self.r = self.proc = None

    def ligar_voz(self, js):
        self.js, self.voz, self.repor = js, True, True
        self.acorda.set()

    def ligar_insignias(self, js, feitos):
        self.ins_js, self.ins_feitos, self.ins = js, feitos, True
        self.acorda.set()

    def parar_insignias(self):
        self.ins = False
        self.acorda.set()

    def _abrir(self, exe):
        import _winapi
        import msvcrt
        le, escreve = _winapi.CreatePipe(None, 0)          # nós escrevemos, o Discord lê
        le2, escreve2 = _winapi.CreatePipe(None, 0)        # o Discord escreve, nós lemos
        self.w, self.r = msvcrt.open_osfhandle(escreve, 0), msvcrt.open_osfhandle(le2, os.O_RDONLY)
        try:
            for h in (le, escreve2):
                os.set_handle_inheritable(h, True)
            si = subprocess.STARTUPINFO()
            si.lpAttributeList = {"handle_list": [le, escreve2]}    # o Discord recebe só estas duas pontas
            self.proc = subprocess.Popen([exe, "--remote-debugging-pipe", f"--remote-debugging-io-pipes={le},{escreve2}",
                                          *self.EXTRA], startupinfo=si, cwd=os.path.dirname(exe), close_fds=True)
        finally:
            _winapi.CloseHandle(le)
            _winapi.CloseHandle(escreve2)
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        resto = b""
        try:
            while True:
                d = os.read(self.r, 65536)
                if not d:
                    break
                *msgs, resto = (resto + d).split(b"\0")
                for m in map(json.loads, msgs):
                    if "id" in m:
                        with self.cv:
                            self.respostas[m["id"]] = m
                            self.cv.notify_all()
        except (OSError, ValueError):
            pass
        with self.cv:
            self.vivo = False
            self.cv.notify_all()

    def pedir(self, metodo, params=None, sessao=None, t=15):
        self.n += 1
        i, m = self.n, {"id": self.n, "method": metodo, "params": params or {}}
        if sessao:
            m["sessionId"] = sessao
        d = json.dumps(m).encode() + b"\0"
        try:
            while d:
                d = d[os.write(self.w, d):]
        except OSError:
            raise ConnectionError(metodo) from None
        with self.cv:
            self.cv.wait_for(lambda: i in self.respostas or not self.vivo, t)
            if i in self.respostas:
                return self.respostas.pop(i)
            if not self.vivo:
                raise ConnectionError(metodo)
        raise TimeoutError(metodo)

    def _js(self, sessao, codigo):
        r = self.pedir("Runtime.evaluate", {"expression": codigo, "returnByValue": True}, sessao)
        if "error" in r:
            raise LookupError(r["error"].get("message", ""))       # a página foi trocada: acha de novo
        r = r["result"]
        if "exceptionDetails" in r:
            raise RuntimeError("O painel não abriu nesta versão do Discord.")
        return r["result"].get("value")

    def _pagina(self):
        for a in self.pedir("Target.getTargets").get("result", {}).get("targetInfos", ()):
            if a["type"] == "page" and a["url"].startswith(self.discord.sites):
                r = self.pedir("Target.attachToTarget", {"targetId": a["targetId"], "flatten": True})
                return r.get("result", {}).get("sessionId")
        return None

    def _vigiar(self):
        """Põe o que foi pedido e, se o Discord recarregar a página, põe de novo."""
        sessao, pronto, fim = None, False, time.time() + 120
        while True:
            try:
                sessao = sessao or self._pagina()
                if sessao and self._js(sessao, "!!(document.body && window.webpackChunkdiscord_app)"):
                    pronto = True
                    if self.voz:
                        self._por_painel(sessao)
                    self._ver_insignias(sessao)
            except LookupError:
                sessao = None
            except TimeoutError:            # Discord travado ou PC dormindo: tenta na próxima volta
                pass
            if not pronto and time.time() > fim:
                raise RuntimeError(f"O {self.discord.nome} demorou demais pra abrir. Tente de novo.")
            self.acorda.wait(2 if pronto else 0.5)
            self.acorda.clear()
            if not self.vivo:
                raise ConnectionError

    def _por_painel(self, sessao):
        pediu, self.repor = self.repor, False
        if pediu or not self._js(sessao, "!!window.__fvAuto"):
            if not self._js(sessao, self.PAINEL):       # já na tela: não mexe nas chaves
                self._js(sessao, self.js + "\n;window.__fvAuto = true;")
            if not self._js(sessao, self.PAINEL):
                raise RuntimeError("O painel não abriu nesta versão do Discord.")
            self.avisar("ligado", f"Painel ligado no {self.discord.nome}. Deixe o Fake Voice aberto.")

    def _ver_insignias(self, sessao):
        """Liga, acompanha ou para as insígnias. Um erro aqui não derruba o Discord nem o painel."""
        try:
            if not self.ins:
                if self._ins_na_pagina:
                    self._js(sessao, "window.__fvInsignias && window.__fvInsignias.parar()")
                    self._ins_na_pagina = False
                return
            modo = json.dumps(self.ins_feitos.get("modo", "variedade"))
            if not self._js(sessao, f"window.__fvInsignias?.modo === {modo} || !!window.__fvInsignias?.parar()"):        # 1ª vez, ou a página recarregou: segue de onde parou
                self._js(sessao, f"window.__fvInsFeitos = {json.dumps(self.ins_feitos)};\n{self.ins_js}")
            self._ins_na_pagina = True
            e = json.loads(self._js(sessao, "JSON.stringify(window.__fvInsignias.estado())"))
        except (RuntimeError, TypeError, ValueError) as erro:
            log_fv(f"Insígnias: {type(erro).__name__}: {erro}")
            e = {"fase": "erro", "msg": "Não funciona nesta versão do Discord."}
        if e.get("conta"):
            self.ins_feitos = {k: e[k] for k in ("conta", "ids", "min", "modo")} | {"preso": True}
        if e["fase"] in ("fim", "erro"):
            self.ins = False
            self.acorda.set()                       # já tira da página
        self.avisar("ins", e)

    def run(self):
        nome = self.discord.nome
        fim = f"O {nome} fechou ou se atualizou. Pra usar de novo, é só ligar outra vez."
        try:
            exe = self.discord.achar()
            if not exe and self.discord.phoenix_instalado():
                raise RuntimeError(f"O {nome} deste PC só tem a versão nova (Phoenix), e o Fake Voice só funciona na clássica. "
                                   "Escolha outro.")
            if not exe:
                raise RuntimeError(f"Não achei o {nome} neste PC. Escolha outro ou use o Copiar script.")
            self.avisar("abrindo", f"Abrindo o {nome}...")
            self.discord.fechar()
            self._abrir(exe)
            self._vigiar()
        except ConnectionError:
            if self.discord.phoenix_aberto():
                fim = (f"O {nome} passou pra versão nova (Phoenix), onde o Fake Voice não funciona. Ligue outra vez "
                       "e não clique em atualizar no Discord.")
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            fim = str(e)
            log_fv(f"Ligar sozinho: {type(e).__name__}: {e}")
        finally:
            self.fechar()
            self.avisar("fim", fim)

    def fechar(self):
        """Solta o canal (o Discord que nós abrimos fecha junto)."""
        for nome in ("w", "r"):
            fd = getattr(self, nome)
            setattr(self, nome, None)
            if fd is not None:
                # a leitura pode estar parada no canal: fechar em outra linha não trava a tela
                threading.Thread(target=self._fechar_fd, args=(fd,), daemon=True).start()

    @staticmethod
    def _fechar_fd(fd):
        try:
            os.close(fd)
        except OSError:
            pass


class App(tk.Tk):
    UPDATE_EVERY_MS = 2 * 60 * 1000   # com o app aberto procura versão nova a cada 2 min (igual aos outros)

    def __init__(self):
        super().__init__()
        global SCALE, SKY
        SCALE = self.winfo_fpixels("1i") / 96.0
        init_fonts(self)
        self.title("Fake Voice")
        self._icon = tk.PhotoImage(data=ICON_PNG)
        self.iconphoto(True, self._icon)
        h = min(S(890), self.winfo_screenheight() - S(60))
        self.geometry(f"{S(560)}x{h}")
        self.minsize(S(560), min(S(860), h))
        self.configure(bg=BG)
        self.update_idletasks()
        style_titlebar(self)
        self.after(150, lambda: style_titlebar(self, repaint=True))   # de novo já com a janela na tela
        self.events = queue.Queue()
        self.screen = None
        self._layout_job = None
        self._msg_marca = None
        self.sky = SKY = StarField(self)
        self.sky.pack(fill="both", expand=True)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll)
        self.auto = None              # o Automatico ligado, se houver
        self.ins_fase, self.ins_feitos = "parado", {}
        self._perg_cover = None
        self._guardando = False
        self.update_pending = None    # versão nova já instalada, esperando a hora de reabrir
        self._update_warned = False
        self._saindo_update = False
        self._veio_de_update = os.environ.pop("FAKEVOICE_ATUALIZADO", None)
        # erro e crash: o mesmo cartão dos outros apps (nada de caixa do Windows com som)
        self.report_callback_exception = self._erro_tk
        threading.excepthook = self._erro_thread
        self._erro_ultimo = 0
        self._erro_cover = None
        if can_self_update():
            self.after(1000, self._update_tick)    # procura em 1 s, até na tela da key
        self.after(1000, self._pf_tick)
        if self._veio_de_update:
            self.write(f"Fake Voice atualizado para a versão {APP_VERSION}.", GREEN)

        # key: sem licença válida neste PC, nada abre
        self._lic_loops = False
        if Licenca.carregar_local():
            self._lic_liberado()
        else:
            ks = Licenca.key_salva()
            if ks:
                self.key_field.set(ks)
            self.show("key")
            if ks and len(ks) >= 20:
                self._do_ativar()          # já tinha key salva (passou o limite offline): tenta sozinho

    # ---------- montagem ----------
    def _float(self, widget, group):
        item = self.sky.create_window(0, 0, window=widget, anchor="nw", tags=(group,))
        self.sky.listeners.append(widget)
        return item

    def _link(self, ctext, command, hover=TEXT):
        """Transforma um texto do fundo em link clicável."""
        sky = self.sky

        def enter(_e):
            ctext._base = sky.itemcget(ctext.id, "fill")
            sky.itemconfig(ctext.id, fill=hover)
            sky.config(cursor="hand2")

        def leave(_e):
            sky.itemconfig(ctext.id, fill=getattr(ctext, "_base", MUTED))
            sky.config(cursor="")

        sky.tag_bind(ctext.id, "<Enter>", enter)
        sky.tag_bind(ctext.id, "<Leave>", leave)
        sky.tag_bind(ctext.id, "<Button-1>", lambda e: command())

    def _build(self):
        sky = self.sky

        def T(text, fill, font, anchor="nw", wrap=False, group="g_all"):
            return CText(sky, text, fill, font, anchor, wrap, tags=("ui", group))

        # comum a todas as telas
        self.t_title = T("Fake Voice", TEXT, F_TITLE)
        self.t_sub = T("Você aparece mutado ou ensurdecido e continua ouvindo a call.", MUTED, F_BODY, wrap=True)
        self.t_warn = T("Contra os Termos do Discord: use por sua conta e risco.", FAINT, F_SMALL, "sw")
        self.t_credit = T(f"feito por Samufado   v{APP_VERSION}", ACCENT_HOVER, F_SMALL_B, "se")

        # ----- abas -----
        g = "g_app"
        self.tabs = []
        for key, nome in (("main", "Início"), ("ins", "Insígnias"), ("perfil", "Perfil")):
            if key == "ins" and not INS_NO_AR:
                continue
            tab = T(nome, MUTED, F_LABEL, group=g)
            self._link(tab, lambda k=key: self.show(k))
            self.tabs.append((key, tab))
        self.tab_line = sky.create_line(0, 0, 0, 0, fill=ACCENT, width=S(2), capstyle="round", tags=("ui", g))

        # ----- início: situação, as duas opções e os avisos -----
        g = "g_main"
        self.luz = sky.create_oval(0, 0, 0, 0, outline="", fill=FAINT, tags=("ui", g))
        self._estado = "desligado"
        self.t_estado = T(ESTADOS["desligado"], TEXT, F_H2, group=g)
        self.opcoes = [(T(nome, TEXT, F_LABEL, group=g), T(txt, MUTED, F_BODY, wrap=True, group=g))
                       for nome, txt in OPCOES]
        self.d_title = T("Depois de ligar", TEXT, F_LABEL, group=g)
        self.d_text = T(DEPOIS, MUTED, F_BODY, wrap=True, group=g)
        self.avisos = [T(a, YELLOW, F_SMALL, wrap=True, group=g) for a in AVISOS]
        self.auto_btn = Button(sky, "Ligar sozinho", self.ligar_sozinho)
        self.w_auto = self._float(self.auto_btn, g)
        self.escolha = Escolha(sky, [(d.chave, d.rotulo) for d in DISCORDS.values()], ler_escolha(), self._escolher)
        self.w_escolha = self._float(self.escolha, g)
        sky.itemconfig(self.w_escolha, tags=(g, "g_ins"))       # a mesma escolha aparece nas duas abas
        self.copy_btn = Button(sky, "Copiar script", self.copiar, "ghost")
        self.w_copy = self._float(self.copy_btn, g)
        self.msg = T(DICAS["desligado"], MUTED, F_SMALL, wrap=True, group=g)

        # ----- insígnias: situação com andamento, o botão e os avisos -----
        g = "g_ins"
        self.ins_luz = sky.create_oval(0, 0, 0, 0, outline="", fill=FAINT, tags=("ui", g))
        self.ins_estado = T(INS_ESTADOS["parado"][0], TEXT, F_H2, group=g)
        self.ins_conta = T("0 de 100", MUTED, F_VALUE, "ne", group=g)
        self.ins_msg = T(INS_DICA, MUTED, F_SMALL, wrap=True, group=g)
        self.ins_trilho = sky.create_line(0, 0, 0, 0, fill=LINE, width=S(6), capstyle="round", tags=("ui", g))
        self.ins_barra = sky.create_line(0, 0, 0, 0, fill=ACCENT, width=S(6), capstyle="round", tags=("ui", g))
        self.ins_parte = 0.0
        self.ins_modo = Escolha(sky, INS_MODOS, "variedade", self._ins_trocar)
        self.w_ins_modo = self._float(self.ins_modo, g)
        self.ins_texto = T(INS_TEXTO["variedade"], MUTED, F_BODY, wrap=True, group=g)
        self.ins_btn = Button(sky, "Começar", self._ins_clique)
        self.w_ins_btn = self._float(self.ins_btn, g)
        self.ins_c_title = T("Ative isto no Discord primeiro", ACCENT_HOVER, F_LABEL, group=g)
        self.ins_c_text = T(INS_CONFIG, TEXT, F_BODY, wrap=True, group=g)
        self.ins_a_title = T("Antes de começar", TEXT, F_LABEL, group=g)
        self.ins_a_text = T(INS_ANTES, MUTED, F_BODY, wrap=True, group=g)
        self.ins_avisos = [T(a, YELLOW, F_SMALL, wrap=True, group=g) for a in INS_AVISOS]

        # ----- ativar a key (igual aos outros apps) -----
        g = "g_key"
        self.key_title = T("Ativar o Fake Voice", TEXT, F_H2, group=g)
        self.key_hint = T("Cole a key que você recebeu do Samufado.", MUTED, F_SMALL, wrap=True, group=g)
        self.key_field = Field(sky, placeholder=LIC_EXEMPLO)
        self.w_key_field = self._float(self.key_field, g)
        self.key_field.entry.bind("<Return>", lambda e: self._do_ativar())
        self.key_note = T("A key fica presa a este PC na primeira ativação. Não funciona em outro computador.",
                          FAINT, F_SMALL, wrap=True, group=g)
        self.key_msg = T(" ", RED, F_SMALL, wrap=True, group=g)
        self.key_btn = Button(sky, "Ativar", self._do_ativar)
        self.w_key_btn = self._float(self.key_btn, g)

        # ----- perfil (a mesma aba dos outros apps; o desenho é refeito a cada segundo) -----
        g = "g_perf"
        self.pf_check = Button(sky, "Checar agora", self._pf_checar)
        self.w_pf_check = self._float(self.pf_check, g)
        self._pf_msg = None          # (texto, cor) embaixo do botão
        self._pf_show_key = False

        sky.bind("<Configure>", lambda e: self._relayout(), add="+")

    # ---------- telas ----------
    def show(self, screen):
        if screen != "key" and Licenca.atual is None:
            screen = "key"              # sem key válida, só a tela de ativar
        self.screen = screen
        visible = {"key": {"g_key"}, "main": {"g_app", "g_main"}, "ins": {"g_app", "g_ins"},
                   "perfil": {"g_app", "g_perf"}}[screen]
        for grp in sorted(("g_key", "g_app", "g_main", "g_ins", "g_perf"), key=lambda g: g in visible):
            self.sky.itemconfig(grp, state="normal" if grp in visible else "hidden")    # os visíveis por último: tem item em dois
        for key, tab in self.tabs:
            tab._base = TEXT if key == screen else MUTED     # a cor que volta quando o mouse sai
            tab.config(fg=tab._base)
        self._relayout()

    def _relayout(self):
        if self._layout_job is None:
            self._layout_job = self.after_idle(self._do_layout)

    def _do_layout(self):
        self._layout_job = None
        sky = self.sky
        W, H = sky.winfo_width(), sky.winfo_height()
        if W < 10 or not self.screen:
            return
        px, gap, P = S(28), S(14), S(20)
        cw = W - 2 * px
        ix, iw = px + P, cw - 2 * P
        panels = []

        def win(item, x, y, w, h=None):
            sky.coords(item, x, y)
            sky.itemconfig(item, width=w, **({"height": h} if h else {}))

        y = self.t_title.place(px, S(24))
        y = self.t_sub.place(px, y, cw)
        foot = H - S(16)
        self.t_warn.place(px, foot)
        self.t_credit.place(W - px, foot)

        if self.screen == "key":
            for t in (self.t_warn, self.t_credit):
                sky.itemconfig(t.id, state="normal")
            y += S(30)
            top = y
            y = self.key_title.place(ix, y + P) + S(4)
            y = self.key_hint.place(ix, y, iw) + S(16)
            win(self.w_key_field, ix, y, iw, S(46))
            y = self.key_note.place(ix, y + S(46) + S(8), iw) + S(10)
            y = self.key_msg.place(ix, y, iw) + S(14)
            win(self.w_key_btn, ix - S(4), y, iw + S(8), S(48))
            y += S(48) + P - S(4)
            panels.append((px, top, px + cw, y, S(16)))
            sky.set_panels(panels)
            return

        y += S(18)
        tx, tb = px, y
        for key, tab in self.tabs:
            tb = tab.place(tx, y)
            x1, _y1, x2, _y2 = sky.bbox(tab.id)
            if key == self.screen:
                sky.coords(self.tab_line, x1 + S(1), tb + S(6), x2 - S(1), tb + S(6))
            tx = x2 + S(20)
        y = tb + S(6) + S(16)

        def cartao(topo, fim):
            panels.append((px, topo, px + cw, fim, S(16)))
            return fim + gap

        if self.screen == "perfil":
            self._layout_perfil(y, px, cw, ix, iw, P, gap, panels, win)
        elif self.screen == "ins":
            p = S(16)
            top = y
            y = self.ins_estado.place(ix + S(22), top + p)
            meio = (top + p + y) / 2
            sky.coords(self.ins_luz, ix, meio - S(5), ix + S(10), meio + S(5))
            self.ins_conta.place(ix + iw, top + p + S(2))
            y = self.ins_msg.place(ix, y + S(4), iw) + S(14)
            x1, x2 = ix + S(3), ix + iw - S(3)
            sky.coords(self.ins_trilho, x1, y, x2, y)
            sky.coords(self.ins_barra, x1, y, x1 + (x2 - x1) * self.ins_parte, y)
            sky.itemconfig(self.ins_barra, state="normal" if self.ins_parte else "hidden")
            y = cartao(top, y + S(3) + p)
            top = y
            win(self.w_escolha, ix + iw - self.escolha.total, top + p - S(4), self.escolha.total, S(28))
            win(self.w_ins_modo, ix, top + p - S(4), self.ins_modo.total, S(28))
            y = self.ins_texto.place(ix, top + p + S(34), iw) + S(12)
            win(self.w_ins_btn, ix - S(4), y, iw + S(8), S(48))
            y = cartao(top, y + S(48) + p - S(4))
            top = y
            y = cartao(top, self.ins_c_text.place(ix, self.ins_c_title.place(ix, top + p) + S(4), iw) + p)
            top = y
            y = cartao(top, self.ins_a_text.place(ix, self.ins_a_title.place(ix, top + p) + S(4), iw) + p)
            for a in self.ins_avisos:
                y = a.place(px, y, cw) + S(4)
        else:
            p = S(16)
            top = y
            y = self.t_estado.place(ix + S(22), top + p)
            meio = (top + p + y) / 2
            sky.coords(self.luz, ix, meio - S(5), ix + S(10), meio + S(5))
            y = cartao(top, self.msg.place(ix, y + S(4), iw) + p)
            for (nome, txt), w in zip(self.opcoes, (self.w_auto, self.w_copy)):
                top = y
                if w == self.w_auto:         # a escolha do Discord fica na linha do título
                    win(self.w_escolha, ix + iw - self.escolha.total, top + p - S(4), self.escolha.total, S(28))
                y = txt.place(ix, nome.place(ix, top + p) + S(4), iw) + S(12)
                win(w, ix - S(4), y, iw + S(8), S(48))
                y = cartao(top, y + S(48) + p - S(4))
            top = y
            y = cartao(top, self.d_text.place(ix, self.d_title.place(ix, top + p) + S(4), iw) + p)
            for a in self.avisos:
                y = a.place(px, y, cw) + S(4)
        # tela baixa (notebook com zoom): o rodapé some em vez de ficar por cima do Perfil
        cabe = max(p[3] for p in panels) < foot - S(16)
        for t in (self.t_warn, self.t_credit):
            sky.itemconfig(t.id, state="normal" if cabe else "hidden")
        sky.set_panels(panels)

    def write(self, text, color=MUTED, segundos=8):
        """Aviso no cartão da situação; depois de uns segundos volta a dica."""
        self.msg.config(text=text, fg=color)
        self._relayout()
        marca = self._msg_marca = object()

        def volta():
            if self._msg_marca is marca:
                self.msg.config(text=DICAS[self._estado], fg=MUTED)
                self._relayout()
        self.after(segundos * 1000, volta)

    def copiar(self):
        try:
            js = ler_script()
            self.clipboard_clear()
            self.clipboard_append(js)
            self.update()
        except (OSError, tk.TclError) as e:
            log_fv(f"Copiar: {e}")
            self.write(f"Não deu pra copiar: {e}", YELLOW)
            return
        self.write("Copiado. Agora cole no console do Discord.", GREEN)

    # ---------- ligar sozinho ----------
    def _escolher(self, chave):
        d = DISCORDS[chave]
        diz = self._ins_diz if self.screen == "ins" else self.write      # a escolha aparece nas duas abas
        if not d.achar():
            diz(f"Não achei o {d.nome} neste PC.", YELLOW)
            return False
        gravar_escolha(chave)
        diz(f"O Fake Voice vai abrir o {d.nome}.")
        return True

    def ligar_sozinho(self):
        self._com_discord(self._auto_ligar)

    def _com_discord(self, fazer):
        """Chama fazer() já podendo abrir o Discord. Se ele estiver aberto por fora, pergunta antes de reiniciar."""
        if self.auto is not None:           # já é o nosso: não precisa reabrir
            fazer()
            return
        d = DISCORDS[self.escolha.atual]
        try:
            aberto = bool(d.achar()) and d.aberto()        # sem ele instalado, o Automatico avisa
        except (OSError, subprocess.SubprocessError):
            aberto = True
        if aberto:
            texto = "Se você estiver em uma call nele, vai sair dela."
            if d.phoenix_aberto():
                texto = ("Você está na versão nova do Discord (Phoenix), e o Fake Voice só funciona na clássica. Ele vai abrir "
                         "a clássica, que pode pedir pra você entrar na conta. " + texto)
            self._perguntar(f"O {d.nome} vai reiniciar", texto,
                            "Reiniciar", fazer)
        else:
            fazer()

    def _auto_pegar(self):
        """O Automatico ligado, ou um novo (ainda sem começar). Devolve (automatico, é novo)."""
        if self.auto is not None:
            return self.auto, False
        self.escolha.set_enabled(False)
        self.auto = Automatico(DISCORDS[self.escolha.atual], lambda tipo, dado: self.events.put(("auto", (tipo, dado))))
        return self.auto, True

    def _auto_ligar(self):
        if Licenca.atual is None:
            return
        try:
            js = ler_script()
        except OSError as e:
            self.write(f"Não deu pra ler o script: {e}", YELLOW)
            return
        auto, novo = self._auto_pegar()
        if self._estado == "desligado":
            self.auto_btn.set_label("Abrindo...", enabled=False)
        auto.ligar_voz(js)
        if novo:
            auto.start()

    def _auto_evento(self, d):
        tipo, dado = d
        if tipo == "ins":
            self._ins_evento(dado)
            return
        voz = self.auto is not None and self.auto.voz
        if tipo == "fim":
            self.auto = None
            self.escolha.set_enabled(True)
            if self.ins_fase in INS_ATIVAS:
                self._ins_mostrar("erro", dado)
        if not voz:                         # abriu só pras insígnias: o Início continua desligado
            return
        self._estado = "desligado" if tipo == "fim" else tipo
        self.t_estado.config(text=ESTADOS[self._estado])
        self.sky.itemconfig(self.luz, fill={"abrindo": YELLOW, "ligado": GREEN}.get(self._estado, FAINT))
        if tipo == "fim":
            self.auto_btn.set_label("Ligar sozinho")
        elif tipo == "ligado":
            self.auto_btn.set_label("Mostrar painel")
        self.write(dado, {"fim": YELLOW, "ligado": GREEN}.get(tipo, MUTED), 15)

    # ---------- insígnias ----------
    def _ins_tem(self):
        """Já tem andamento guardado no modo escolhido?"""
        return bool(self.ins_feitos.get("min" if self.ins_modo.atual == "tempo" else "ids"))

    def _ins_trocar(self, modo):
        if self.ins_fase in INS_ATIVAS:
            return False
        self.ins_modo.atual = modo
        self.ins_texto.config(text=INS_TEXTO[modo])
        self.ins_parte = 0.0
        feitos = len(self.ins_feitos.get("ids", ()))
        self._ins_mostrar("parado", INS_DICA, feitos, 100)
        return True

    def _ins_clique(self):
        if self.ins_fase in INS_ATIVAS:
            if self.auto is not None:
                self.auto.parar_insignias()
            self._ins_mostrar("parado", "Parado. Clique em Continuar pra seguir de onde estava." if self._ins_tem()
                              else INS_DICA)
        else:
            self._com_discord(self._ins_ligar)

    def _ins_ligar(self):
        if Licenca.atual is None:
            return
        try:
            js = ler_insignias()
        except OSError as e:
            self._ins_diz(f"Não deu pra ler o script: {e}", YELLOW)
            return
        if self.ins_fase == "fim":
            self.ins_feitos = {**self.ins_feitos, "ids": []}            # terminou os 100: começa outra leva
        auto, novo = self._auto_pegar()
        self._ins_mostrar("abrindo" if novo else "procurando", "Pode levar alguns segundos.")
        auto.ligar_insignias(js, {**self.ins_feitos, "modo": self.ins_modo.atual})
        if novo:
            auto.start()

    def _ins_evento(self, e):
        if self.ins_fase not in INS_ATIVAS:
            return                          # chegou atrasado: a pessoa já parou
        tempo_de_jogo = self.ins_modo.atual == "tempo"
        if e.get("modo", self.ins_modo.atual) != self.ins_modo.atual:
            return                          # ainda é do modo anterior
        if e.get("conta"):
            self.ins_feitos = {k: e[k] for k in ("conta", "ids", "min")}
        feitos, total = e.get("feitos", 0), e.get("total", 0)
        texto = e.get("msg", "")
        if e["fase"] == "rodando" and tempo_de_jogo:
            texto = f"Agora: {e['jogo'][:40]}. Pare quando quiser."
        elif e["fase"] == "rodando":
            falta = total - feitos
            tempo = f"{falta // 60}h{falta % 60:02d}" if falta >= 60 else f"{falta} min"
            texto = f"Agora: {e['jogo'][:40]}. Faltam cerca de {tempo}."
        elif e["fase"] == "fim":
            texto = "Os jogos já passaram. A insígnia pode levar 24 horas ou mais pra aparecer."
        self._ins_mostrar(e["fase"], texto, feitos, total)

    def _ins_mostrar(self, fase, texto, feitos=None, total=None):
        self.ins_fase = fase
        nome, cor = INS_ESTADOS[fase]
        self.ins_estado.config(text=nome)
        self.sky.itemconfig(self.ins_luz, fill=cor)
        self.ins_modo.set_enabled(fase not in INS_ATIVAS)
        if self.ins_modo.atual == "tempo":
            m = self.ins_feitos.get("min", 0)
            self.ins_conta.config(text=f"{m // 60}h{m % 60:02d}")
            self.ins_parte = 0.0
        elif total:
            self.ins_conta.config(text=f"{feitos} de {total}")
            self.ins_parte = feitos / total
        ativa = fase in INS_ATIVAS
        rotulo = "Parar" if ativa else "Continuar" if self._ins_tem() and fase != "fim" else "Começar"
        if self.ins_btn.text != rotulo:
            self.ins_btn.set_label(rotulo, "ghost" if ativa else "primary")
        self._ins_diz(texto, YELLOW if fase == "erro" else GREEN if fase == "fim" else MUTED)

    def _ins_diz(self, texto, cor=MUTED):
        self.ins_msg.config(text=texto, fg=cor)
        self._relayout()

    # ---------- guardar no PC ----------
    def _oferecer_atalho(self):
        """Uma vez só, e só pelo pacote: guarda o app numa pasta fixa e cria o atalho."""
        marca = os.path.join(APP_DIR, "atalho.txt")
        if not getattr(sys, "_fakevoice_pacote", False) or guardado() or os.path.exists(marca):
            return
        if self.update_pending or self.auto is not None or self._perg_cover is not None or self.screen == "key":
            self.after(5000, self._oferecer_atalho)
            return
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(marca, "w", encoding="utf-8") as f:
                f.write("perguntei")
        except OSError:
            return
        self._perguntar("Guardar o Fake Voice neste PC?",
                        "Ele cria um atalho na Área de Trabalho, e você não precisa mais extrair o zip pra abrir.",
                        "Criar atalho", self._guardar, "Agora não")

    def _guardar(self):
        self._guardando = True          # não se atualiza no meio da cópia
        self.write("Criando o atalho...", MUTED, 40)

        def fazer():
            try:
                guardar_no_pc()
                self.events.put(("guardado", None))
            except Exception as e:
                log_fv(f"Atalho: {type(e).__name__}: {e}")
                try:
                    os.remove(os.path.join(APP_DIR, "atalho.txt"))      # pergunta de novo na próxima vez
                except OSError:
                    pass
                self.events.put(("guardado", e))
        threading.Thread(target=fazer, daemon=True).start()

    def _guardou(self, erro):
        self._guardando = False
        if erro:
            self.write("Não deu pra criar o atalho. O app continua funcionando por esta pasta.", YELLOW, 15)
        else:
            self.write("Atalho criado. Da próxima vez, abra o Fake Voice pela Área de Trabalho.", GREEN, 15)

    def _perguntar(self, titulo, texto, sim, acao, nao="Voltar"):
        """Cartão de confirmar, no mesmo visual do cartão de erro."""
        if self._perg_cover is not None:
            return
        cover = self._perg_cover = tk.Frame(self, bg=BG)
        cover.place(x=0, y=0, relwidth=1, relheight=1)
        cover.lift()
        card = tk.Frame(cover, bg=INSET, highlightthickness=1, highlightbackground=LINE, padx=S(22), pady=S(20))
        card.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(card, text=titulo, bg=INSET, fg=TEXT, font=F_H2).pack(anchor="w")
        tk.Label(card, text=texto, bg=INSET, fg=MUTED, font=F_SMALL, justify="left",
                 wraplength=S(360)).pack(anchor="w", pady=(S(4), 0))
        bts = tk.Frame(card, bg=INSET)
        bts.pack(anchor="w", pady=(S(16), 0))

        def sair(fazer=None):
            cover.destroy()
            self._perg_cover = None
            if fazer:
                fazer()
        self._botao_simples(bts, sim, lambda: sair(acao), primary=True)
        self._botao_simples(bts, nao, sair)

    # ---------- atualização ----------
    def _update_tick(self):
        if self.update_pending:
            if self._can_restart():
                self._show_updating(self.update_pending)
        else:
            threading.Thread(target=self._check_update, daemon=True).start()
        # na tela da key procura a cada 1 min (a pessoa está parada esperando); com o app aberto, a cada 2 min
        self.after(60 * 1000 if self.screen == "key" else self.UPDATE_EVERY_MS, self._update_tick)

    def _check_update(self):
        try:
            info = install_update()
        except Exception as e:
            if not self._update_warned:      # sem internet: anota uma vez só
                self._update_warned = True
                log_fv(f"Não deu pra procurar atualização ({e}).")
            return
        if info:
            self.events.put(("updated", info))

    def _can_restart(self):
        """Só reabre parado: nunca no meio de conferir a key nem com o painel ligado (o Discord fecharia junto)."""
        return self.auto is None and not self._guardando and not (self.screen == "key" and not self.key_btn.enabled)

    def _updated(self, info):
        self.update_pending = info
        log_fv(f"Versão {info['versao']} instalada.")
        if self._can_restart():
            self._show_updating(info)

    # ---------- tela "Atualizando" (o mesmo cartão em todos os apps) ----------
    UPDATE_WAIT_MS = 2800     # quanto o cartão fica na tela antes de reabrir (igual em todos)

    def _icon_small(self):
        if getattr(self, "_icon_s", None) is None:
            f = max(1, round(64 / S(36)))
            self._icon_s = self._icon.subsample(f) if f > 1 else self._icon
        return self._icon_s

    def _card_atualizando(self, parent, v, news):
        """Ícone, "Atualizando o Fake Voice", "Indo pra versão N. Ele reabre sozinho em instantes.", novidades e barrinha."""
        card = tk.Frame(parent, bg=INSET, highlightthickness=1, highlightbackground=LINE, padx=S(20), pady=S(18))
        tk.Label(card, image=self._icon_small(), bg=INSET).grid(row=0, column=0, rowspan=4, sticky="n", padx=(0, S(12)))
        tk.Label(card, text="Atualizando o Fake Voice", bg=INSET, fg=TEXT, font=F_H2, anchor="w").grid(row=0, column=1, sticky="w")
        tk.Label(card, text=f"Indo pra versão {v}. Ele reabre sozinho em instantes.", bg=INSET, fg=MUTED, font=F_SMALL,
                 anchor="w", justify="left", wraplength=S(280)).grid(row=1, column=1, sticky="w", pady=(S(3), 0))
        if news:
            tk.Label(card, text=news[:180], bg=INSET, fg=FAINT, font=F_SMALL, anchor="w", justify="left",
                     wraplength=S(280)).grid(row=2, column=1, sticky="w", pady=(S(7), 0))
        trilho = tk.Frame(card, bg=LINE, height=S(3), width=S(280))
        trilho.grid(row=3, column=1, sticky="w", pady=(S(12), 0))
        trilho.pack_propagate(False)
        bar = tk.Frame(trilho, bg=ACCENT, height=S(3), width=0)
        bar.place(x=0, y=0, relheight=1, width=0)
        steps = 28

        def grow(step=0):
            if step <= steps and bar.winfo_exists():
                bar.place_configure(width=int(S(280) * step / steps))
                self.after(self.UPDATE_WAIT_MS // steps, grow, step + 1)
        grow()
        return card

    def _show_updating(self, info):
        """Padrão de todos os apps: com a janela na tela o cartão cobre a janela; minimizado, aparece no canto da tela."""
        if getattr(self, "_upd_cover", None) is not None:
            return
        v = info.get("versao", "")
        news = (info.get("novidades") or "").strip()
        try:
            if self.state() == "iconic":
                top = tk.Toplevel(self)
                top.overrideredirect(True)
                top.attributes("-topmost", True)
                top.configure(bg=LINE)
                card = self._card_atualizando(top, v, news)
                card.pack(padx=1, pady=1)
                top.update_idletasks()
                x = top.winfo_screenwidth() - top.winfo_reqwidth() - S(18)
                y = top.winfo_screenheight() - top.winfo_reqheight() - S(60)
                top.geometry(f"+{x}+{y}")
                self._upd_cover = top
            else:
                cover = tk.Frame(self, bg=BG)
                cover.place(x=0, y=0, relwidth=1, relheight=1)
                cover.lift()
                card = self._card_atualizando(cover, v, news)
                card.place(relx=0.5, rely=0.5, anchor="center")
                self._upd_cover = cover
        except Exception:
            self._upd_cover = None
        self.after(self.UPDATE_WAIT_MS, self._restart)

    def _restart(self):
        cover = getattr(self, "_upd_cover", None)
        if not self._can_restart():
            if cover is not None:
                cover.destroy()
                self._upd_cover = None
            return
        try:
            env = dict(os.environ, FAKEVOICE_ATUALIZADO="1")
            subprocess.Popen([sys.executable], cwd=os.path.dirname(sys.executable), close_fds=True, env=env)
        except OSError as e:
            if cover is not None:
                cover.destroy()
                self._upd_cover = None
            self.write(f"Feche e abra o Fake Voice para usar a versão nova ({e}).", YELLOW)
            return
        self._saindo_update = True
        self._on_close()

    # ---------- key (igual aos outros apps) ----------
    def _do_ativar(self):
        k = self.key_field.get().strip()
        if len(k) < 20:
            self.key_msg.config(text=f"Cole a key inteira ({LIC_EXEMPLO}).", fg=RED)
            self._relayout()
            return
        self.key_btn.set_label("Conferindo…", enabled=False)
        self.key_msg.config(text=" ", fg=MUTED)
        self._relayout()

        def work():
            st, msg = Licenca.ativar(k)
            self.events.put(("ativou", {"st": st, "msg": msg}))
        threading.Thread(target=work, daemon=True).start()

    def _ativou(self, d):
        self.key_btn.set_label("Ativar")
        if d["st"] == Licenca.OK:
            self.key_msg.config(text=" ", fg=MUTED)
            self._lic_liberado()
        else:
            self.key_msg.config(text=d["msg"], fg=RED)
            self._relayout()

    def _vivo_tick(self):
        """"Estou ligado" a cada 2 min: o painel de keys mostra quem está online e soma o tempo de uso."""
        threading.Thread(target=lambda: Licenca.ping("vivo"), daemon=True).start()
        self.after(2 * 60 * 1000, self._vivo_tick)

    def _lic_tick(self):
        """Re-checa a key de hora em hora (e ao acordar o PC, ou se o servidor recusou o "vivo")."""
        agora = time.time()
        acordou = agora - self._lic_relogio > 180
        self._lic_relogio = agora
        if acordou or Licenca.ping_recusado or agora - self._lic_ultima > 3600:
            Licenca.ping_recusado = False
            self._lic_ultima = agora
            self._lic_checar()
        elif not Licenca.carregar_local():
            self._lic_checar()                               # passou do limite offline
        self.after(60 * 1000, self._lic_tick)

    def _lic_checar(self, manual=False):
        def work():
            st, msg = Licenca.revalidar()
            self.events.put(("lic", {"st": st, "msg": msg, "manual": manual}))
        threading.Thread(target=work, daemon=True).start()

    def _lic_liberado(self):
        """Key válida: entra no app (e liga os sinais pro painel de keys, uma vez só)."""
        self.show("main")
        if self._lic_loops:
            return
        self._lic_loops = True
        ev = "vivo" if self._veio_de_update else "abriu"     # voltar de atualização não conta como "abriu"
        threading.Thread(target=lambda: Licenca.ping(ev), daemon=True).start()
        self._lic_ultima = self._lic_relogio = time.time()
        self.after(4000, self._oferecer_atalho)
        self.after(3000, self._lic_checar)                   # confere a key no servidor logo ao abrir
        self.after(60 * 1000, self._lic_tick)
        self.after(2 * 60 * 1000, self._vivo_tick)

    def _lic_resultado(self, d):
        if d.get("manual"):
            self.pf_check.set_label("Checar agora")
            if d["st"] == Licenca.OK:
                self._pf_aviso("Key conferida. Tudo certo.", GREEN)
            elif d["st"] == Licenca.SEM_CONEXAO:
                self._pf_aviso(d["msg"], YELLOW, segundos=0)
        if Licenca.atual is None and self.screen != "key":
            log_fv("Licença perdida: " + d["msg"])           # perdeu a licença: pede a key de novo
            self.key_msg.config(text=d["msg"], fg=RED)
            ks = Licenca.key_salva()
            if ks:
                self.key_field.set(ks)
            self.show("key")
        elif self.screen == "perfil":
            self._relayout()

    # ---------- aba Perfil (a mesma em todos os apps) ----------
    DIAS_SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")

    def _pf_tick(self):
        if self.screen == "perfil":
            self._relayout()       # contagem ao vivo
        self.after(1000, self._pf_tick)

    def _pf_aviso(self, texto, cor, segundos=4):
        self._pf_msg = (texto, cor)
        self._relayout()
        if segundos:
            marca = self._pf_msg

            def limpar():
                if self._pf_msg is marca:
                    self._pf_msg = None
                    self._relayout()
            self.after(segundos * 1000, limpar)

    def _pf_checar(self):
        self.pf_check.set_label("Conferindo…", enabled=False)
        self._pf_msg = None
        self._lic_checar(manual=True)

    def _pf_copiar(self):
        k = Licenca.key_salva()
        if not k:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(k)
            self._pf_aviso("Key copiada.", GREEN)
        except tk.TclError:
            self._pf_aviso("Não deu pra copiar agora, tente de novo.", YELLOW)

    def _pf_mostrar(self):
        self._pf_show_key = not self._pf_show_key
        self._relayout()

    @staticmethod
    def _ha(seg):
        return ("agora há pouco" if seg < 60 else f"há {int(seg // 60)} min" if seg < 3600
                else f"há {int(seg // 3600)} h" if seg < 86400 else f"há {int(seg // 86400)} dias")

    def _layout_perfil(self, y, px, cw, ix, iw, P, gap, panels, win):
        sky = self.sky
        sky.delete("pf_dyn")
        tags = ("ui", "g_perf", "pf_dyn")
        d = Licenca.atual or {}
        p = Licenca.perfil_salvo() or {}
        ks = Licenca.key_salva()
        agora = time.time()
        exp = (d.get("exp") if d else None) or p.get("expira") or 0
        vitalicia = exp == 0
        vence = exp / 1000 if exp else None
        ativada = p.get("ativada", 0) / 1000 if p.get("ativada") else None
        dono = str(p.get("dono") or "").strip()
        id_discord = len(dono) >= 15 and dono.isdigit()   # o painel às vezes guarda o ID do Discord
        nome = dono if dono and not id_discord else "Você"
        final = d.get("k") or (ks[-5:] if ks and len(ks) >= 5 else "?????")
        dias = int(p.get("dias") or 0)
        plano = "vitalícia" if vitalicia else f"plano de {dias} dias" if dias > 0 else "com prazo"

        def txt(x, yy, text, fill, font, anchor="nw", width=None):
            kw = {"width": width} if width else {}
            return sky.create_text(x, yy, text=text, fill=fill, font=font, anchor=anchor, tags=tags, **kw)

        def bb(i):
            return sky.bbox(i) or (0, 0, 0, 0)

        def pill(x, cy, text, color, right=False):
            t = txt(0, 0, text, color, F_SMALL_B)
            x1, y1, x2, y2 = bb(t)
            w, h, padx, pady = x2 - x1, y2 - y1, S(9), S(3)
            left = x - w - 2 * padx if right else x
            top = cy - h / 2 - pady
            round_rect(sky, left, top, left + w + 2 * padx, top + h + 2 * pady, (h + 2 * pady) / 2,
                       fill=mix(BG, color, 0.16), outline=mix(BG, color, 0.45), tags=tags)
            sky.coords(t, left + padx, top + pady)
            sky.tag_raise(t)

        # situação da key
        falta = (vence - agora) if vence else None
        if not d:
            st_txt, st_cor = "Sem key", RED
        elif vitalicia:
            st_txt, st_cor = "Ativa", GREEN
        elif falta <= 0:
            st_txt, st_cor = "Vencida", RED
        elif falta < 3 * 86400:
            st_txt, st_cor = "Vence logo", RED
        elif falta < 7 * 86400:
            st_txt, st_cor = "Vence em breve", YELLOW
        else:
            st_txt, st_cor = "Ativa", GREEN
        cor = RED if falta is not None and falta < 3 * 86400 else YELLOW if falta is not None and falta < 7 * 86400 \
            else ACCENT_HOVER

        # ---------- topo: avatar, nome, situação ----------
        top = y
        av = S(52)
        ax, ay = ix, top + P
        sky.create_oval(ax, ay, ax + av, ay + av, fill=ACCENT, outline="", tags=tags)
        txt(ax + av / 2, ay + av / 2, nome[:1].upper(), "#ffffff", (F_TITLE[0], 18), "center")
        nx = ax + av + S(14)
        n = txt(nx, ay + S(3), nome, TEXT, F_H2)
        if lic_hwid() in DONO_HWIDS:
            pill(bb(n)[2] + S(8), (bb(n)[1] + bb(n)[3]) / 2, "Dono", ACCENT_HOVER)
        txt(nx, bb(n)[3] + S(3), f"Key …{final} · {plano}", MUTED, F_SMALL)
        pill(ix + iw, ay + av / 2, st_txt, st_cor, right=True)
        y = ay + av + P
        panels.append((px, top, px + cw, y, S(16)))

        # ---------- tempo de key ----------
        top = y + gap
        yy = bb(txt(ix, top + P, "Tempo de key", TEXT, F_LABEL))[3] + S(10)
        if not d:
            n = txt(ix, yy, "Sem key", RED, F_TITLE)
            aviso, aviso_cor = "Feche e abra o Fake Voice de novo pra colar sua key.", RED
        elif vitalicia:
            n = txt(ix, yy, "∞", ACCENT_HOVER, F_TITLE)
            n = txt(bb(n)[2] + S(10), yy, "Vitalícia", TEXT, F_TITLE)
            aviso, aviso_cor = "Sua key não tem prazo. É só usar.", MUTED
        elif falta <= 0:
            n = txt(ix, yy, "Venceu", RED, F_TITLE)
            aviso, aviso_cor = "Fale com o Samufado pra renovar.", RED
        else:
            x = ix
            f = int(falta)
            for num, uni in ((str(f // 86400), "dias"), (f"{f % 86400 // 3600:02d}", "h"),
                             (f"{f % 3600 // 60:02d}", "min"), (f"{f % 60:02d}", "s")):
                n = txt(x, yy, num, cor, F_TITLE)
                u = txt(bb(n)[2] + S(4), bb(n)[3] - S(7), uni, MUTED, F_SMALL, "sw")
                x = bb(u)[2] + S(16)
            aviso = "Tá acabando: fale com o Samufado pra renovar antes de vencer." if falta < 7 * 86400 else ""
            aviso_cor = cor
        yy = bb(n)[3] + S(12)
        if d and not vitalicia and ativada and vence > ativada:
            total = vence - ativada
            resta = min(1.0, max(0.0, (falta or 0) / total))
            hb = S(8)
            round_rect(sky, ix, yy, ix + iw, yy + hb, hb / 2, fill=FIELD, outline="", tags=tags)
            if resta > 0:
                round_rect(sky, ix, yy, ix + max(hb, iw * resta), yy + hb, hb / 2,
                           fill=RED if falta <= 0 else cor, outline="", tags=tags)
            yy += hb + S(8)
        if ativada:
            txt(ix, yy, f"Ativada em {time.strftime('%d/%m/%Y', time.localtime(ativada))}", MUTED, F_SMALL)
        if vence:
            lt = time.localtime(vence)
            vtxt = f"Vence {self.DIAS_SEMANA[lt.tm_wday]}, {time.strftime('%d/%m/%Y às %H:%M', lt)}"
        else:
            vtxt = "Não vence nunca"
        yy = bb(txt(ix + iw, yy, vtxt, MUTED, F_SMALL, "ne"))[3]
        if aviso:
            yy = bb(txt(ix, yy + S(10), aviso, aviso_cor, F_SMALL, width=iw))[3]
        y = yy + P
        panels.append((px, top, px + cw, y, S(16)))

        # ---------- uso ----------
        if p:
            top = y + gap
            sp = S(10)
            tw = (cw - 2 * sp) / 3
            mins = int(p.get("tempoMin") or 0)
            dur = f"{mins // 60} h {mins % 60:02d} min" if mins >= 60 else f"{mins} min"
            criada = p.get("criada") or 0
            tiles = (("Vezes que abriu", f"{int(p.get('aberturas') or 0):,}".replace(",", ".")),
                     ("Tempo com o Fake Voice ligado", dur),
                     ("Key criada em", time.strftime("%d/%m/%Y", time.localtime(criada / 1000)) if criada else "—"))
            bot = top
            for i, (lab, val) in enumerate(tiles):
                x1 = px + i * (tw + sp)
                lb = txt(x1 + S(14), top + S(12), lab, MUTED, F_SMALL, width=tw - S(28))
                bot = max(bot, bb(txt(x1 + S(14), bb(lb)[3] + S(4), val, TEXT, F_H2))[3] + S(12))
            for i in range(3):
                x1 = px + i * (tw + sp)
                panels.append((x1, top, x1 + tw, bot, S(14)))
            y = bot

        # ---------- detalhes ----------
        top = y + gap
        yy = bb(txt(ix, top + P, "Detalhes", TEXT, F_LABEL))[3] + S(10)
        vx = ix + S(150)

        def row(lab, val, mono=False):
            nonlocal yy
            l_ = txt(ix, yy, lab, MUTED, F_BODY)
            v_ = txt(vx, yy, val, TEXT, F_MONO if mono else F_BODY, width=iw - S(150))
            yy = max(bb(l_)[3], bb(v_)[3]) + S(7)
            return v_

        mostrar = self._pf_show_key and ks
        v = row("Key", ks if mostrar else f"FAKE-•••••-•••••-•••••-{final}", mono=True)
        if ks:
            ly = (bb(v)[1] + bb(v)[3]) / 2
            m = CText(sky, "Esconder" if mostrar else "Mostrar", ACCENT_HOVER, F_SMALL_B, "w", tags=tags)
            m.place(bb(v)[2] + S(12), ly)
            self._link(m, self._pf_mostrar)
            c = CText(sky, "Copiar", ACCENT_HOVER, F_SMALL_B, "w", tags=tags)
            c.place(bb(m.id)[2] + S(12), ly)
            self._link(c, self._pf_copiar)
        hw = lic_hwid()
        row("Computador", f"Presa a este PC ({hw[:8]})")
        row("Versão do Fake Voice", f"v{APP_VERSION}")
        uc = Licenca.ultima_checagem()
        row("Última checagem", self._ha(agora - uc) if uc else "—")
        ate = d.get("ate") if d else None
        row("Roda sem internet até", time.strftime("%d/%m às %H:%M", time.localtime(ate / 1000)) if ate else "—")
        yy += S(6)
        win(self.w_pf_check, ix - S(4), yy, S(170), S(48))
        yy += S(48)
        if self._pf_msg:
            yy = bb(txt(ix, yy + S(6), self._pf_msg[0], self._pf_msg[1], F_SMALL, width=iw))[3]
        yy = bb(txt(ix, yy + S(12), "O Fake Voice confere a key sozinho de hora em hora. Pra renovar, aumentar o plano ou "
                                    "trocar de PC, fale com o Samufado.", MUTED, F_SMALL, width=iw))[3]
        y = yy + P
        panels.append((px, top, px + cw, y, S(16)))

    # ---------- erro e crash (o mesmo cartão em todos os apps) ----------
    def _erro_tk(self, exc, val, tb):
        self._erro_mostrar(val, "".join(traceback.format_exception(exc, val, tb)))

    def _erro_thread(self, args):
        if args.exc_type is SystemExit:
            return
        tb = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        self.events.put(("erro", {"exc": args.exc_value, "tb": tb}))

    @staticmethod
    def _texto_ticket(tb):
        return f"**Fake Voice v{APP_VERSION}** — erro em {time.strftime('%d/%m/%Y %H:%M')}\n```\n{tb[-1500:]}\n```"

    def _erro_mostrar(self, exc, tb):
        log_fv("Erro não tratado: " + tb.strip())
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(os.path.join(APP_DIR, "ultimo-erro.txt"), "w", encoding="utf-8") as f:
                f.write(self._texto_ticket(tb))
        except OSError:
            pass
        if self._saindo_update or self._erro_cover is not None or time.time() - self._erro_ultimo < 30:
            return
        self._erro_ultimo = time.time()
        try:
            cover = tk.Frame(self, bg=BG)
            cover.place(x=0, y=0, relwidth=1, relheight=1)
            cover.lift()
            card = tk.Frame(cover, bg=INSET, highlightthickness=1, highlightbackground=LINE, padx=S(22), pady=S(20))
            card.place(relx=0.5, rely=0.5, anchor="center")
            topo = tk.Frame(card, bg=INSET)
            topo.pack(anchor="w")
            tk.Label(topo, image=self._icon_small(), bg=INSET).pack(side="left", padx=(0, S(10)))
            tt = tk.Frame(topo, bg=INSET)
            tt.pack(side="left")
            tk.Label(tt, text="O Fake Voice deu um erro", bg=INSET, fg=TEXT, font=F_H2, anchor="w").pack(anchor="w")
            tk.Label(tt, text="Já anotei o que aconteceu. Dá pra continuar usando.", bg=INSET, fg=MUTED,
                     font=F_SMALL, anchor="w").pack(anchor="w")
            curto = f"{type(exc).__name__}: {exc}"[:300]
            tk.Label(card, text=curto, bg=FIELD, fg=RED, font=F_MONO, anchor="w", justify="left",
                     wraplength=S(360), padx=S(12), pady=S(10)).pack(fill="x", pady=(S(14), 0))
            tk.Label(card, text="Se continuar acontecendo, clique em Copiar erro e mande pro Samufado no ticket.",
                     bg=INSET, fg=FAINT, font=F_SMALL, anchor="w", justify="left",
                     wraplength=S(360)).pack(anchor="w", pady=(S(10), 0))
            bts = tk.Frame(card, bg=INSET)
            bts.pack(anchor="w", pady=(S(16), 0))

            def fechar():
                cover.destroy()
                self._erro_cover = None

            def copiar():
                try:
                    self.clipboard_clear()
                    self.clipboard_append(self._texto_ticket(tb))
                    b1.config(text="Copiado!")
                except tk.TclError:
                    pass

            def pasta():
                try:
                    os.makedirs(APP_DIR, exist_ok=True)
                    os.startfile(APP_DIR)
                except OSError:
                    pass
            b1 = self._botao_simples(bts, "Copiar erro", copiar, primary=True)
            self._botao_simples(bts, "Abrir pasta", pasta)
            self._botao_simples(bts, "Continuar", fechar)
            self._erro_cover = cover
        except Exception:
            self._erro_cover = None

    def _botao_simples(self, parent, text, cmd, primary=False):
        bg, fg, hov = (TEXT, "#0b0b0d", "#ffffff") if primary else (FIELD, TEXT, LINE)
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=F_LABEL, padx=S(14), pady=S(8), cursor="hand2")
        b.pack(side="left", padx=(0, S(8)))
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.config(bg=hov))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        return b

    def _on_close(self):
        if self.auto is not None and self._perg_cover is None:      # X de novo com a pergunta na tela: fecha
            self._perguntar(f"O {self.auto.discord.nome} vai fechar junto",
                            "As insígnias ainda não terminaram e vão parar." if self.ins_fase in INS_ATIVAS
                            else "O painel só funciona com o Fake Voice aberto.",
                            "Fechar os dois", self._sair)
        else:
            self._sair()

    def _sair(self):
        if self.auto is not None:
            self.auto.fechar()
        if Licenca.atual is not None and not self._saindo_update:
            t = threading.Thread(target=lambda: Licenca.ping("fechou", timeout=1.5), daemon=True)
            t.start()
            t.join(1.6)
        self.destroy()

    def _poll(self):
        try:
            while True:
                kind, d = self.events.get_nowait()
                if kind == "updated":
                    self._updated(d)
                elif kind == "ativou":
                    self._ativou(d)
                elif kind == "lic":
                    self._lic_resultado(d)
                elif kind == "auto":
                    self._auto_evento(d)
                elif kind == "guardado":
                    self._guardou(d)
                elif kind == "erro":
                    self._erro_mostrar(d["exc"], d["tb"])
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("samufado.fakevoice")  # ícone na barra de tarefas
    except Exception:
        pass
    App().mainloop()
