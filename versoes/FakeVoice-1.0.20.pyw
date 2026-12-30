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
import datetime
import hashlib
import json
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
import tkinter.font as tkfont
import urllib.error
import urllib.request
import webbrowser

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
INSIGNIAS_JS = r'''/* Fake Voice: insignias de variedade e de tempo de jogo, e o Void (gasta orbs de verdade).
   Variedade: mostra um jogo por vez, 1 minuto cada, ate chegar em 100. Tempo: mostra um jogo so, no tempo real, ate parar. Nao le o token.
   Orbs: manda pro Void a quantidade que a pessoa confirmou (qtd), num envio so. Nao tem volta: na duvida (pagina recarregou, resposta perdida), nunca tenta de novo sozinho. */
(() => {
  if (window.__fvInsignias) return;
  const TOTAL = 100, MINUTO = 61000, ESPERA = 2000, LIMITE = 150;   // LIMITE x ESPERA = 5 min pra pessoa entrar na conta
  const antes = window.__fvInsFeitos || {};      // de onde parou (o Fake Voice guarda): { conta, ids, min, modo, preso }. preso: a rodada ja tinha comecado, so segue na mesma conta
  delete window.__fvInsFeitos;
  const modo = ["tempo", "orbs"].includes(antes.modo) ? antes.modo : "variedade";
  const VOID = "1586948886608478208";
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
  async function mandarOrbs() {
    if (!Number.isSafeInteger(antes.qtd) || antes.qtd < 1) return acabar("erro", "Quantidade de orbs inválida. Nada foi enviado.");
    est.fase = "rodando"; est.msg = "Enviando os orbs.";
    try {
      await api.post({ url: "/users/@me/virtual-currency/orb-void", body: { sink_id: VOID, quantity: antes.qtd, batch_timestamp: new Date() } });
    } catch (e) {
      const recusou = e?.status >= 400 && e.status < 500;      // so aqui e certeza que nao gastou
      return acabar("erro", recusou ? `O Discord recusou (${e.body?.message || e.status}). Nada foi enviado.${antes.qtd > 1 ? " Tente um número menor." : ""}`
        : "Não deu pra saber se foi. Confira seus orbs no Discord antes de tentar de novo.");
    }
    acabar("fim", "");
  }
  let voltas = 0;
  const comecar = seguro(async () => {
    if (parou) return;
    if (modo === "orbs" && antes.tentou) {
      est.ids = [...(antes.ids || [])]; est.min = antes.min || 0; est.conta = antes.conta || "";
      return acabar("erro", "O Discord recarregou no meio, então parei. Confira seus orbs antes de tentar de novo.");
    }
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
    if (modo === "orbs") return mandarOrbs();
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
ARTE_B64 = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAQDAwMDAgQDAwMEBAQFBgoGBgUFBgwICQcKDgwPDg4MDQ0PERYTDxAVEQ0NExoTFRcYGRkZDxIbHRsYHRYYGRj/2wBDAQQEBAYFBgsGBgsYEA0QGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBj/wAARCAGcAt4DASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD4x0ueUSYSVkPYLx/Wt5YLiYiSR2Yepz/jXN6ST9uUY7ivXdJs7Q6QjSINxHpVxA734aeKfDmg+AtT0/UNMjuLm5XEbsASvFdh8NdTL3pVU2jJxjjg9q888J+HodQvCpIC54BAr2fw3oVlogEoAHfNUhXOs1+aT+yiZAcbeK+f/G2opbu/zENkng9K9l8UeKbGHTWRnBG3+lfOfizWbO/1KRRjGa0ugucXa6HceLfFcFhDJhpn2kn3OO5r7H8K/DH4b/B3wRDrWvWkF9fvGG8uQbucZ718iWF42j6wmo2MgEkZBUjtzmuxu/GnifxxOsN/cSzhAFVRkjFZ2Edf47+Neqa7qb6Todja6dZKSqrGiqcfUVD4Q+GY8U3Q1DVp/NLkHnnH615R4k0nU9JnWfY4JOQAK2tK+KGt+F/DohNyBMw+Ve496Vijtvip4D8G6DYxxfaIkmUZO0DI/WvEL/xFbWMR0/QIRAnR5wuGb8qzvEPiTVPEepSXV/dSSFmyNxNZ8caKoY5Bz270rgOJuJJd8ztI7ngnJJ+vNPFskZ3sCzHs3IH05q5bw+VAbiQjjkA1EGDsXfgE8UgE8tVyGAGBk/5zUukWAv8AUTfTqDAnCrjrj8apyl7m5SxTOXPJHpXWQRpY26w4CqijJ9aYBdMWZLOMAg98dB6dauxqIkVVwBjBAz/jVKzUyTPM/XPH0q9jPHrVWIsJLMkFu85JIjGTn/8AXXI2xMgadyd0rEkY6enetTxJcGPTFgi4aVgo96zF/dopHQLikVccQNwPPPTj/wCvWpp9mTA1y2MD2/8Ar1VsLR727SMn5ByTXRXSLa6ZKEGAkZ/lRYZztqDIkcS/ebpx7/WuzsgtpZomCSevOP5GuZ0GHzQshH3V4/OumHbPQUCuc54/i3eH7e+JLGCcEHBPB/Gn+GLjemwEjhT1I/rWh4ntTd+DbyEHlY9wH05rlPDF0Vks5C2N3yt+eKLBc9HmVZbZo3BIKkZJNL4dumlsTYzbvMt2IzkcqfwpBncqn6VShlGneJ0cHCTjaRRYYmu2M10jCJ2juUYSRSA9COQOtQXN0Nf8Mx6iEAvrT93cDJJIHcjNbWqKC6yAlc8ZFctcTtoXiJNWRP8ARbrEVzGOhPQE1VhXI7DUbiwvkvrRmVwRlNxAP616/o+p2+p6Sl3CEYSDDggde/BFeO38a2upmOMfJIN6N1HNbPhTXG0vVAkrA20p2tH6Giwz0zRTZaZqF34L1uYr4Z8QnZG0gBWwuv4JFGPlG4gmuVVbzwr4ruNJvHkSW3l2sUwpJ4IZfTggmuq1bTbfXdEmsnIZJIwUbvkDIYH61i65dDxN4Ii1a4BXX9DIsdUfHzTQ5/dy+7ZJBIzxSsK59j/Ab4uL4u0uHw1rcqHV4Ix5c5xtuI+g/EV7aQsEoljB8sjlAv61+ZXg3xRfaRqNtd2E7wXVvJvicHGD/dr9C/hv45svHngO21eBlFxgJdRA5KSAY5/nSsFztUckckEEcAdq85+Kvwb0H4l6OWlRLPVo/mt79FG5SOgbAJYZ7V3W/wCzn5jiMkZz61cVy64B49RSasFz4o8AXo+B/wAS9Q0fxzpmx5F2x3Kwh1kXPUcY/I15f+0H4t8O+J9fkutCt1WJhg/IE5/KvvD4ofC7Q/ib4Mm0rUIgl0qsba7X78TY4wfTPWvz38efDbWfCHiq60PX7dxPEf3cuPkmTsQe5oC54lICkvKjn2/+vQAS2AB+X/166270KAyEBhn61ly6TLHJhBn3q4q4zL8mQg43fl/9elW3k77vy/8Ar1tQwTQDDpkd+K1La1gnUFlCmq5URzHOwaXJMQVLdfT/AOvWzaeHJZNpYMOe4/8Ar10FlZwB1wV4NdDDZRbQwU56jBq4xTDnRy9v4atxhZeSeOn/ANerB8K2rHCEFvx/xrfljdTwKrB3gk38k/yq+RCOevfBs6R+ZGpxjPf/ABrnbrT7m1k2upAHqD/jXrFvrEbRCOTJ7EYp89npOpRhWjUE8HNHIgPH0Vtw/wDr1aRB6HP4/wCNeizeCLSQ74WAHasi/wDCk1rymSKdkBz1vZGXnJz+P+NaEWlTMOM/5/Go4ZZLK4KSL0rXtdXiBUMO9FkA238O3UgG0Hnp/nNaKeFdQMfCufpn/Gtyx1i08tTmul0rWLZ8Atx71fKiW7HnEmhX8B2sH/WmnT7iNTujb8h/hXq161rNhlC81nSw2xXkDBFHIguedIuwgFP0FWkIA9/oK6qfSrWbJUAVUh8PLLcbQ1OyC5RgcbFzj8hWxZyIy4AB/Kte08ENLEDuANOfwndWhJDcVcYphctWTBUBzxj1rdsrlPMUHaB06Vy8FtNExTeSR2rRgMyYJB4qkkYttH1F8HLxZLF7cAZA+v8AWvVpQBGScYHXgV82fB7X/smviB3wHAGDX0pxPb5z94A1wYmNp3Oim9DGuAnmE4X8hTIFw+7auPoKmvICjVXQkcVrCKcbhZmisqhQBj8hUiz8jkfkKzTIR0qWMM3eodNFcxrJKrDk/wAqkwPas+GKTeDnvWiB0rlmrbFBgegowPQUtFIBuPakfCxs3oKcThc1k6/qUemaDcXUjhcKev0ojG8rCbsj5/8AiTqAfxDNvIbk4yM/1rzqbV1jOARmpfGGvG+1idy2eSB+dcHd3x3nk17cbKOxy3Otk18AHcQBis278Qx7PkcH8a5Ga/Y5G41Qnunx9/8ASsroaubt7r7EnG38qwbzU3mJJPHpx/hVCaUsc1UkZuuai5rclnu8joo/D/61Zs8+7KkA54zgUsrkmqsjc8nFRKSGfTHw1/aM0Dwz8IW0fVo5n1WwhaO0VVOJMg9+34181a7rV3rev3Wr3crNc3UjSynOc5PA59qoSEAcAZz1NVZZDzUcqAJbgklcn8zVWRm7E4/z70r5PPeonJxTenQCJy2f8/41GTx1/nTnJHWo8g0AHbv/AJ/Gm8HqM/Uf/XqURueQpprMEOGGKiUUOxyGj26GeNiOc16nZGP+zEWMZIWs7w/8OtVl1MWxjbaj4Jx719CeFPgu02mrJKp6c5FYRiWeOad4lk0WQELtyetdnpvxBfUIRC7soHH1p3j34bHTbsRxR5z0wKxdK8AamIxLGGUD5ulVykm7qNlc6rbNIszAHtmuIfwBeX2ovhiTXZWZ1Gwu0s5mbk4IIr0HS9IuLSFb+VVdCMkccUAeNWvwm1h32jlT7Zr1Twd4FsvDsBl1ARq6ruye1djp/iLTUn8p1VSvoK8T+M3xREUsum6PJl2yCyHt3oHYxPjB49sDqTadpMMZePKmTHevDp5JbyYyzOWdjnPaklmnu7x5LiVmdzuJapEUIcDmobGEcYRcsKfbxm4vwqjKLzTJpCEwB14rR01Ft4jcnoRzSAbqL5K2cZ4XBYiqx+6EI4FICz+ZM3JZutVrqRo7ElMl5DtUe5oA0vDcBmvbjUGGFVtiZ71tXr7pY4DyxOTirOh6DqCWFrp8NnO04XcVCHJJ6UuoeH9f0fUFn1bTri2Rx8hlXGapIB1qgSPnipsg8ZxUCnK5PWpOiEt2Gau4rHLa/cGbxBb2wPEQywpAfl56CqDS/afE905GdvFaMalmC+tQI6XR7byrEOx+Zjn8KsaqyjSrgk8bCP0qW3UJZRL3AqvrH/IGnPsf5UrlFXw2v+h59gP1re781h+HP+Qf+NblMkV0WezaGTo4IYV5fpZa2E0JOGgnIx6c5r08EhhivOr+AWvjXU4QMo7B0/GgD0i1l861imHO7kflVfWU8y1Dx8PH86ke3NV/D8xm0RCTkqdtX7hC8Jz0xigosyTC80OCdTngKcVm31nDqFjLbzZxIP8Avk9qXRpD/Zd3aH70Umam4PXpVEnGwXsslq1hNzNZMRuPVl9KtxsJCGVTjHX3qHxFALHWYNURdsUnySioreQxTEFmKSZ2+xxSuUes+CNca90z7DcN++g+4O7CrWo3UfhnxXb61JEsum3StZalFtJ3RONpbHqATXmulajPpmpxX0JP3hlfUA816zdxw694YbaVZZod6nHfFFxWOGvbM6Pr89mHY+S4ZGBzuQnKmvdPgD8SR4U8cxR3kzLpWolLecDoj5AV/wAzXhD3TXejW7XEZW805zYTFjy8Q5jz7gsw/Cr2jXBt9QEUhJVjgYP3TSEfqVKI7q2GTvhlUYKnnBHUGsXRdZMOty+HNQ3faYh5sEh4WaMn+YrhvgP4+Xxl8NUsLp9+paWoglA6ug+63NdV4+0i91Hw+usaHKY9Z0xjc2rjpIQMtGf94Db+NNu4HcpIpXG0jI4P1rh/id8MND+JXhiTT9Rj8u7Xm3u04eI46D29a1PBniuz8W+ErXWLRvmbKTQn70Uo4ZSO1dQrBkwRzis9QPy/+Jnwz8Q+AfEEtpqMLNAzkQTohw498d/rXnUl29uw3xlhnj/63rX6lfErwRpXivwvcRajYfa4Qjb0X7xGOqnsRXwT8TvhTP4SlF7b5vdEuGb7PeL1Qjqj/wB0j9a2g11KPLBq1ueHXrUUmoQA/Jx9KS806CPODxkjNZMsUaglGyPWnzC5TWg1jy5OM8nrmuu0vXoii73yfc15oFAOd1TpdyRDCkfnQpNBZHqkutwlsZWkW+gm4+U54rzaLUmC/MSad/ak4YGJyBWvORZno0kSOQY2ApqJcRvlZBiuGh8QXUZGWJ5rVt/EjMPnquZC1OxGp3MChdxNRXPiLCFZEJ+tY0GtW8qjftFOurnT5IcgqTilzFWMzUL6G5mYhQM+grO3hWGD3qadod52YANVTszxTuhFuO8lVgA5ArUs9VuIWGJjjNYOanSQ7aLg43PSNCv7jUL61szNgzSrGGJ6ZIGf1rqfF+kv4V8UXWjvcpcmHBEiHIAZc4ryawv3hwVcqR0YdRWjNrcty7zTSvJI+C7yMSSelPmYrHQvqxjPFPttdZbgMeM1yhuxIOtLHNzkdRVcwWPXdL8TgRqu7261pzayJ48Kc147DqU0XA4re03W2QKHOeepq4SEdbPJIJfMTrVu01ONVCzICaz7LUIbhRkqasvZQv8AvEfk1poQ9Tq9C1iOx1OG6h+UqR396+qPA/ia31zQ4gXUyKB3r4oRJoX++cCvRvh541utCv0DSbo9wyD9ayr01NCjKx9dSxJMvI61V/s4b8g8VU8P67a63p0VxE6ZK8gHvW0OtedzSirHTdPYzZbDHIan21thhmr7AMcd6QIQeDS52HKCxqvQU+iipGGaQkYNHGKazqqkkgD1Jpb7CvYCyqpJYYHNeHfGHxmqQf2Tbn1LsDXWfEHx9aaJpj21tKhnOQSD7V8x+INafU7uW4nmLMzZFduHpW1ZlN3OY1G4d7hmGeck1hXEpZ+tbN04cn6daxZkPmHg812yd1YxKMrfPVWY5FXJom5+U1TkhfkgGsuU1KrLngZJqJ7efYW8t8euKvwK6uMrnmumtb2E6Q1q1upYg/NipsM86mJXqCPwqlIzFgADXVXtqRNIxj45NY8jQqclQMe1ZuFx3MaVXB5U1UkB9K2ZpoiDgCqbRrKcY5PFVYZmHHQ0wgZrdh0KS4IxmrQ8JykZ30nG4rnKSBT06/Sr+h6RJqWpLCASDgdK3R4UckZeux8I6KllqKuyA8ilYZtaF8J4rqwWSQZ471l638Grt7sfZIjt9hXvGiuqaZGQoAx6V0mmXdi7OJwpIHalIpanE+CvD2lXJjkVI2cncea9jhs4dP04iKJdoXsa+Nfhb8QdZn1eK1JJXIU8GvtDQLeXU/D6TPk7o8/pWKdijwH4ha1bR+IlWZchW6Yrb8Niz1LT0aGJRkY6Vt+M/hmNW1FpmDCodA0NNDT7Oz4C9M1XMKxzniHwSkkpu4wEcHJIrmk1S9ivBpUjDyyNpz6V6Z4k1iCzsHJZcH3rwzxh4g061tLi/jl2ygHac9OKzuIyvij4ls/CunmGzcPeSKdzqfu5FeOeE/h74t+J+vP/AGXZvK7HJlfO0Z96wPEOt3Gu6+0s87Ng9ScivuT4AeL/AAd4K/Z9l1kiIXcQJkHdiBnFFyj5S+Ivwb1/4Zw2w1sxb5gCFTBrzkgbsH1r1P4xfFDUfiJ4zur+4k/cI5SFM9BXk1xIwj4HLcCoAahM1wTjhTitO9drfSo4AMNIcfnVO1i/eKuOOpp+pSF9VSEHIjXJ9qAG5JRRjGBVbzWfxBp8MWNySq+D0yGB5qwOvXFUtJBm8ZcD7i5JoA+2fAnxm+GZ0OP/AISTTFsL6JAjSLDuEgA9QO9eV/Gf4k6N498SQw6FbbLGzBVJCuN9ePatPjZEQCKXTSfs3TA3dqoDXUEKAaS8k8vTpHB52kfpTz90fSqOrShNOCZ5Y4p3A5LTPnvLyZuu7FbNuN1wqjrWHo5Lec3ZnNbtlzfKB6ikSdki/uFHfAqnq4P9jTjvj+lXFYbBg/w1W1Ib9LnA5O0n9KdkUU/Df/IPX61u1z3hkk2TA9FbmugBB6UWFYXBPA61xXi6JYfFFndj5ROpQ+5Fdqc4461y3jqIHRrW5H3oZwc+gJpCLnhSb5ri2Y4AwVFdJJzCQK4vw/MY9eg5wJYyPqa7Tqpx2oKMi3kMHiyaEcJNESB6nFXz9xhWTet5XiGxnPBZtn61qh8k8cE1RJQ1mzTVNDntm/iBKkfwkDiuRsJWvNLVTxLHkEehFdr5ghvhGeVPauIuIjpXjWaDpBd/MPQVI7mvZT/aLRckBkO0+3vXofgLWAbl9FmbC4MkBJ6ZHK15aW/s/VROR+5mwH9FPat+0uJbW6ivICN0JDgDjI64oGdP4gsfsXjKWORwLfU4/KJI6P8Awv8AgcVm27y7S7ttmRih+qnBrovFUf8Aa/hG11KA5kTDKw7GudaQNqSzKMpfQpdKemCQQ36rQKx7n8BvHn/CKfE7TLuWQiyv8WN2M8HJAV/zNfa1jqyR+LLrQ5hiRUW4gOcq6E8n3Nfmdo04S4a3ZmG/kMDyp7Yr7N0vxzLe/CPwl8SAym50m4Wx1Be/lngk+uBzTsInvtQPwd/aKhDy+X4W8WSfMpPywXX972Br3+GZHjWeNiUZQck5BB6V5F8dPB8PxA+A16unx7ry3jF9aSocsGQb+D7gVl/s2fFJfG3w4j0XUZP+JvpAEMwbOZE6BqQrnvY5i+UDn8q8C+Lfh2y8LtP4hudPlvPCeoYTV9PjXd5DN8oniHYjOfwr3lW/gxntiq+pWFpqOkXGm3kAlt5ozFIhGdykY71m3Yq5+a3xD+Ed7oPiG3/s2RbvSdRXfp19HysinnaewYdK8v8AEvhW/wBAZTddGHavri6tz8PvHV78KfGZk/4Ru/kM+k37ZP2RmPBB7DJGa8E+MNlrmneKZdH1hAWhOYpEHyzR/wALZHXjvVLUZ47tbscH1qQQySQSzAoAjAbWPJ9xU0tuCSOlV2Dbz90k9Sa0AAT3p6sAOTTOncUUAS7gelPWRlHFRJTz0pkliOZyOCBUvmvx81U4s7qnBG4A0nJpgTl3P8VKhbuamt4UkAUsMnitEaT+63Bs45NakmerZGKmjRjxTZVET7VpVkAjPPOKsdyZWdRxnFSLK46mrd9c6JJpViNMtbiG8EeLxpWBVz2wKzw2elAi3HcAEA1bimPXNZWcc1ahfjkiqA1Y33datxzFMYFZKS46GplnOetJOwrHR2uoSpgKcH2rbtdYmCgNIMD3riornDDJ7+uK6vVtJg0K1sHk1m1ubm5j8zyLf5gg/wBo+tXzE2Ogg1kMPnwa1bTUrcEPkA+tcDBdHb1Wr0dz8mRIvHpWsZE8qPcPCfxIm0KZB9pZo8jivfvCnxO0jWoI45JVjlIHJPWvhhdQIH+sbFaVh4knsnDxTSKR0waznCMwi3E/RGG7guIw8MqOD3U1MCD0NfE/h740avpBVBdM6jsxJzXoFj+0VKkI8+JWbvXM8LLoa+0R9M9qazKFJLAV86TftHp5J8uFC2PWuX1b9oLUroERN5YIxgULCyYe0R9Palr+m6ZAXublV47mvJPG3xdRYpLTTHIIBG8fSvn3WPiRququzTXLlT1BJ6Vzj+IJJNzM/vznmtqdGMXcynJs7HV9avNWvHmuZmfJ4zWctkZ0OSMmuej1kNzVyDxAE4Vga6LoImqdELcE0LoEf8RBqBPEG/KAjd0qVdUlxlmWjQfKhk2i26ZG0Gs+XSYcHCCpbvWNrcvzWZLreF+ZhgmndDsTrpcAbBAq1DYQx8tjArF/tqPdkUyTWxgjd1qLoZpX9payIQuDkYNcreaJG7HbVmXV+fvUi6g0uAF/HFFgMYaAfM5IxWna6FAACVXNaNvFNOwyvBrVg09gME0rDuZ1vooyCucZq8ulMpHpWokawRkHrimm4wORVcqEZcliq0kNx9jnDKQcU+9vVXNc3fXpMh25BPSs2rFHoVr42dIhboxB6V0GlDV79GnheQgj+GvB4ry5S93c8HNe9/DnxdbQ6OY7ghSFrGRUTW+D3wfs7Yx3FxEpfOckV9N6fpK6dpaQoAAoxxWJoenDTggCBcDNdSbpGtMb1zisCjmNY8ld2TyQRzXhPxE8QjQRJPEwOMnivTPHM13ErvDIe/Svlr4oSanc2Uwd34zUgcF4p+Kl3qU72ySkZJAANeZ+KtfmnjXT/NYs3L89jUMsR0/zdRugC2SFB7ntXMvI1zePcyudzdvSgVgVdpzgf1Fa1r4g1az0x9Phvpfs0n3o84FZdB6UFWJHlZnBOOhzVZ233ixf3Rk+1SHC5fPAFQ2ZZlaRxyW61IjQs+bjnpVYv5upXMvbIANWrbALH2qjZ5aJpD/ExNAEzkLGxPQAmoPCYM2sXM44xxUtwQtpIT/cNN8H4S0u5z3brQBo6g5e92ntV2wOLLP+1WXKxed2PXP6VoWLf6AfZhmmncDbBLBcVi61L+9EQOcc4rZU7UDegzXMXMpmvHkznJwKLgZeiEfZnyefMNb+nqf7RjGOpGK53RCDE4/6aNXSaYc6tCPyouSdYoIUA+lMuFL2zqB1Uj9Kl/wpCNykevFIoxvDx2w3C+j4rfj6Vg6LiO7uov8AarbVsEVXMBNWN4nt/tXhS7CruKR7wPcc1s57ioriJJ7Ka3bpIhU/iKCTgdNuhGdNuug8wAn2JxXpQ+4mO4ryRXaPQpExh7acDHp81ep6dN5+mwSg5yuf0oHcxvEbCGW2lBxsnBz7ZrWT5gVzyQMVj+LeNN3jswatO3ffbxSA/eUH9KdwsM1CIeVHKvUEA1heLtPF5pcGoQ/K8LqCR6Zrpp08y3ZO+Dj61nQqlzpUtlIMhsq59KQjnfL+16Y9rIMSocHPHOKm0q5kULbXGS6L+7c/xCuxn8NTX/wssfGlmig2rfYNQiHXIYYc/gRzXP22mvqAmsY2C3C5ns39cDJjoKOu8N3RuNHvdHlOQVLqevasZpc6ckZG17O4ZM/7DjcB+BzVbQNRaG/jkYFZIz5cy9OferF9GV12WMDCXMZ/NDkfmKALts7RXEcq89Gr6P8AgJfjW9P8VeA7hw9vq2nNc2qnnbIqkHA9c1802zn7OSBuI4r0v4UeJz4Y+I2g6urhY4r5YJv+uUhCf1Jp3FY+z/gn4gHiT4T21tckST2LNYzBupAJwSPpXyamu3HwJ/bFv/JJGmvcgSQ9A0Eg6fhnNe4/CDUh4e/aJ8Y+D1kCw3Upubcfhn+Rry/9tfw01l4t0rxZbQr++gMcpA67DkH64J/KixNj7a02+t9QsoL+1O+KZBIjZzwVyRWluBUn0r5z/ZR+Io8WfCSPRLqcSXmmkKHJyWjPQ/0r6GQZG3djNQ4lHkv7Qvw4Tx78NZbiziT+1dNDXFu5HJAGSv6V8rafIPin8Pj4R1BAfE2hxSS2NxIQHuIwDugJPcY4zX3fZakLm7udMmQ+dCAdrDO5W4zXwt8fvC+ofCv48L4i0Bja2t84vrV04CODkqfbIpx8xnieqeGrmJ2Xy9rKSpUrggjgiucm0K6DnCfpX0f4vh07xD4c0/x/pKoLbU/3d3AOPIuABnP1zmvN7yzhKMYwmc+tbqKZHMeYtpFzEMshx9Kqy27xnlSK9IPkr8ksSn3qvNplpc5IVaOQOdHnyKc4wadjBwa7yPwzA7criq+oeEAE3xE5x2FHIFzj4wATSt1qxc6bc2UxBVsd6gX5qzadxj45dhGCQe1XotSuEQgtkVQ2+1OHTFaCsWWlMrbs804NxVYMQQKfuOarmEWAxxxUsbdKrK2amShvsBZ7cVYnkhdgYIjGABkZ6n1qoG4pynitAJ0lI4zzVlHzyao8g5qeNjUvQC5vB+6OasJMxAO4bh37/SqiDd0q1FbuW4HWgVi1FcSAdeKsx3mCAAagSyuNv3P0qRbOcHoa0iFi4t3UyXDHvVMW06jLAYp2119aegWNFZCfSpVlKjhj+dZYkK8kml+0n1oTaFyo0zO+D8x/KmNOcckE1nm54605JdxHNUpWJLRuCBnJpv2hmUkHpzVmy0+S8k2qjMe2BWpceF7+C28xrVlTGScdqhu4nG5z5upQucD2HrXrXg74ZWusfCbUvHeu6wbSzt1YRRxDO5wOh/GvILiNopG7Y6fWtqH4ha/bfDuXwQtyP7Kkm84pjnO7NJqxajYqtcTxTsY5XKhyACO3Y05tWulH3+Ky21LKjAx2I9aRbxG4x1q7odie41C4lbOTVUzTucEnFWVkiI+bFPVrfsBmlcRXjVmxyc1dhsZJcAnrxTkaMLkAVct58EYWkTdli00FGALlTWxb6TaRD5sVm/b2hXk4qJtWbOMHHetLod2dEq20PCID708ThegFYEd+HX72KX7Wv96nzBc1prrntWfcXwQHntVOW6UnIasy6uSc4OeKXMMlu70uSMisyQh3yx4qrPc/N0qs91WTlco0C1uhzgnFSxa41plYHKg+hrAlux0NU5plZs5xUPUpaH6aXGqxRW5csowDXJX3xAtbSVkaZQo45rhtT8bwGB1WVccjrXg/j7xbcFpWtrkjk9DXOUe8+KPiTpMtsyeehbB714T438VQXcEqxYOT0Brxa58UarcXbK9y/Wq+va5dWvhvzGfM9xlEB646ZqQOa8Sao2o6uY4cCGJiB/tetZSgCmIpJ3HnJyc+tT7fagBMijrxTimOoxSYycUrl6FW6kIjdB3OKsQriBVxjjNVZvmuYI/fJq+rAduAKRA9W8uCVm4wp/lVayUrZopGDjn86fO2bWYk44pbcful+lA7EN+dumTEnH7uneHv3Hh2U92bFRakMaTKc/wCn6WSugwr/eJJoEWCecitPTypidM8dazMirunh3n8mNWZ2O0KoySfakmBs3UpTTmdMk9OKd4N8F6h4z1C4t7KdIo4Y2lkkbov1Pauy+FPw6g+J/xDl8LatPd6Zb2tqbmSWNSG9uDXR6v8J/iv4G8Z694S8Fh73Rr23XfqLRAKqn5Tk9iM1VmFj530y2lh1HUIwpeOKYoWXp14Nb2lc6vAe1Z17pWo+GvGl7ol+5EsMxSQRnIY9QcjjpmtLSSP7UhGRnnjNImx13bNKOopAflxSjqKCjH01dmrXgYYO6tcdazbUAavckd8GtKgCYEbetITzkc4qPJpVJpp3FY891O2FrqmsW2PvAShf6123hmfzdEUZztUVgeJYNuuQ3Cp/r4Gjf6irvhCUvbBc/KY8/rTCxa8VLu0uRRyfL4+tW9NcPpls4OQUBFQeJl/4l7Y/un+VM0Fy+g25P8ACij+lAzZBGQe1ZMJMWq3NsCBkhlzWoD8mfSs66h2ask3qDn8KdiT2L4ErZ3114k8H6nEs1nqEf2lYz06GNsfgQa8617w3deGPHF1o0hKSWkm6BwPvLnKn+VdX8Ir02HxZ0q7U7YpZPsjE9CrrkH869M+P3hhX0qz8XW0YWa1cRXG0dVY4yaRdj508TWYsdQt9dgXZDeL5c0Q6K471FeTFrrTJs7i0pXj0YcV2F3pker+FAgGFlJgP+xIF3L+dcDC8gtrW0dT50F2FOeuMUBY1rYFLt48cE5xWxaDdDOikoxi8xCP7y81lzjyr2Jh0fvWtYMI7pSRnHGPUGgR7xL4lfTPj14G8aqVjj1WytzMR0OR5bE/iK9T/aw0uLUvgxb6mUDfZ7lWLYzhZBt/rXzJq9+1z8J/B96rkz6fJPabvQJIXX9CK+s/EyDx5+yHLK37yWXSfPUL3eMZ/pVEnyB+yd41k8HfHtvDl5K/k3UrQEHpz0/nX6TwTbmXJzkcD0r8gdauZvDPjzSfFtg5jaKZTIRx0cD+lfql4J8QxeIPAOk68jg/aLRWOPYYP6g0xWL3itn0q8s/E0HyC1fy7jHRom4JP0GTXnn7Tng2Pxt8A7m/sYllutOH2yB1GW2bcsv5CvXZ1tdU0Z7efbJb3MWxuM8dDXM+C5zfeGtR8Jaria409mtZt/G+Nvu8fQ1nJFn59fC3WTLPqngDUXKRaqu6DecCG6UEqRnoGwo/Gsq7vHtbua3nTEkLlDkYrZ+MfhxvCfxHuZLBWgntLsxNjg5DBkb8RtH4VX8XRw6wLDxVbKFg1eASyqvRZl+V1+ufmxW0JEWOfl1CGQY4yeKpLqQhmxzin/2dGWGHpr6MzEtv4ra6HZGlb65DuG5iK27bVreaMDcMfWuEm0iZWJRmp9tBdxtt5HpzRck7C+tbK7BKgEkVxGo6R9mld0Hy109hY3kiAs/Wtm+8I6lDpqT3dnPGknKu6YB/Ghq5R5YYiOuaBGc8ZrodU0prdiQvArNjeNX2lefpU8ormc4YHoacpOOa1swMQCoqZNPhuc7CufY0uURkKcYzTzIB0rYOhts4NVJ9MmizgE4ppWAqLJUiuaZ9nuAfump47ecjGw/lVagPVsrThIQeKb9mmTko2KMEHkYoauBbiuduM1o298BIrY6VigE9KXcynqaQHdW2pQtDyBx61P8A2lbjkha4WOWTIwxqfzpM9RTUrAdnLq1oYjhVzis6TUYn6KBXPee/oKPtD+1LmQG2bgNwAOaekYcZ3VhrOwI+arCXrr3p86A2RbhuAOvvVixsvNn2HJB7Vjx37uQFPXivQvh9okmr6vEsgO3PX8aVxcp7R8HvhtDqCrc3URKYBGRXpvxE8KaPp/hBhHCgYKQePat7wpPpfhfwrGpkTcEGSTjtXjfxg+KUFzFLZW8gwDjg1CbGfOPinyU1CYRLgK5HFcnLKd3Bq9q+oNcXMjFs7iTWHJKSeDWjdwLX2gjqaT7UR0NZ7SknAPNN+cc80XA1kupG6MTV+1Z2xuB61zyTyAjCn8qsrf3EYwMg0+YVjtLVYdmXPNWftcEIIwK4FtYvEHLE1XfWbljgseaXMM9Aa/hdsEj86jaeH1H51wX9pzA/fFI2rz/89BRzgd2buNR8rD86jF4obJfj61wv9sT92FH9qSHjccfWjnFyndtfxnjIqvJMHJ2jNcvb6guBuP61rW2oxbecGjnFqLclhk4rJubp1JFa815Ayn5R0rHuPLkkzio0HdlGS6b+I4qB7knoa9N8AeGPhlq9rcyeN9cvbF0UskcI+8QOleX6qltDrV2NNLy2glZYjN97aDxRzFnst8dWvLuRYGYL7GvOPFj31nKYpmPPXNeyXWoQ6HcSLPEAffrXjPxC1qG/vy0S8e9YlHM6dH9su0U9M/MfQVg+ItQ/tLxDLtbFvAAiAdMitvzv7L8KXOpN96UmKIe5FcfFnyCHBLu24mpAsxYxmvX/AIG/CyH4o+Mv7JuLlIEVC2fevIIeBg8V6H8NPHmpeBPE8Or6a5jlUjI/vc0AX/ip8MbrwD4uuNJnjkMaE7HI6ivMZovKYgV9NfFT43aR8SfCkcN/paJqUaYNwo5PFfNt6EackbgM8VIGTF82oyA8hRxVwfdNU7Tm6mbsTiruDnigdiKZh9ll/KnxOQiDHGKhk5tZcd2qQAgqPQUDIdSx/ZUo/wBnFO0//kE2yj0JNM1EE6bMBTtO/wCQXB/uf1oJLeBXWfDbxBpPhv4mWOp6yiPax5BZhkIT0bHtXJZIIJ6V12g/D+TxJ4UfUxqSxy7iEi29RSsEdT6u8P6hp2peI28XeFry0lLReRcz24AwAM8/St/xN8VtX0D4Ja3qOg3GlaqXVt7+bnYG4PA5yBk182+BLK+8C6heeHE1lohqsOQicLuIwce/Ndj4t0bw14b+E3h65hsB59pqkDXLqhf7RHvBYsB6c9q1TubWPnvTdI8UfED4pxwWti8mo3jLvLAhB6sT2AzX1Yf2QdP8PfC+68W6v42la7srVrhreJB5QIUtt3d+mK6hfE/g3xZpstz4EhtZnhjAlktYDFJCWwcZwPTGK6TwPrdldrPoXjjUol0mW2ZHt7qURggggsc+gqeUVkfGZCh/3bbkydrDuOxoBwc1q+I4dNtfF+q22jTRz6fDdyJbSxn5THnj9Kyj0OakyKKAJ4gkXs0Y/Or1VZRt1W3c9HUj8RVodaAAdadTR1px6VUUBheKY86bb3AHMU2CfY1R8IylVjQH+Jk/DrW5rVubnRLmPGTtLL+Arl/Ck2JGTP3JTz7UAdH4kdhZSA9kJ/So/DTZ8PoD1AH+NR+J5D9jnbPHln+VP8NjGkSL3UoP05oA3UwUx61DKPNu4YscvuUfUjAqVDhc0yY7Lm1lX+GdP/QhVCsbnhW5a0WG9BINrcRyE/7rAH9K+w9V0+28Q+Fp7G7RWjuoGTJ5ABXg/ma+PbC3Meo6tYFgq4l/DK5FfXPh/ULdPh9p2pahdJbRrZo7yyHAXAySfypWLPmnQdMk+1a/4SvJVt5kgd4pHIAilgbcDnpyBXmGsywvrtnrsCkQTMouAg4WQfLk/wA69G8TX9j4z+NjX+kwTx6GJ0E8pyv2l8/Nj/Z/nW/8U/hva6JCt3Yw+Tp96nlyRoOIn25U/nRYDy6+XFvuHO0hgfrV2ykzJHIDwcHNZ1m7SaXNBcLtuLeQwyA89BxV6wwII8dQcYpEm5BcmTwXqGlydbXVzMB/syRjI/Q19a/AbXBqf7OkNnMQy21y1k4b+63HP518eO/lXlzGDzeIrk/7jf4V7r8A9cktfhn42sM4No0V6oJ+7g//AFjTuKx86/EnQpY7TVNOuI9kkEshjyMfxnpX2H+yV4s/tj9n7RbO5k3vBNNZEE5OUwwz+ZrxT9om3tlv5LqwgAMa/wCkyMMKoYA9fX261N+yl4hfRNJ1S2mkQ2yajb3oCH7qyHY/4dKExWZ9peBNZW+0i/sXYedp169q4J52j5s/qKxtXuV8LfH7SdQdtttrkBsLjPC+anzKfr82Pwrn/CGqLpP7S/iDQm2+Tq1pFfRKem5QUP58Va+P9rO3wqGv2bsbrRbtL5SOMAMM4/KnJDueT/tg+F7a21mw8SCLEOoRG0udg6OvKv8AXJx+FfM3hm4nvfBmt+G5DmSyc6la+i7RiQfiuTX3L8aNIT4k/soT3lsQ1wlmNRideuVGW/8AQTXwP4U1RdJ8aWmoXIJt/MEV0n9+OThh/OknYRWN7IGxnmrUOouQAa1viF4r8MardWmleH/C8GjjT1MMtxHJue4brk1xYu1H3TzWlwOoF2jD5gakimiLZwK5qK9ORuarcV4M/eq9BWPRvCsto+uWCXK/IZ0ViTxgsK+qPjJeaDafBkRSxwrIUQWoQYOTjFfD8GqmFhtZgQeCO1bt94w1TV4oF1TVLi5EK7EWRsqB24quYY7UB9oJyorIbRFlcuOKnOpQkZLUR6nED1NK4rGZc6M8eSAeOar2yy2033eM1vG+hkByxNVnELkk4FMLEkd4WUDIzVyNFmQlgDxWDLIsMmQKs2+qhcAinYRtR2UDj/VD61et7GBRzGprOtdSQ4+XjNbFvdRNGelXcBs1taFMeSv5VgajZWo3FVxgV0T/AD/d5qlcWYkyD3qQOZSG3HWleO3z2/OrV5pkqvlScDms6W1kXnHSlYCU+SqnBFV3YAHBquyOG5BpSBjnOaQDvNHpSec3pUfajOOad0A/zWpfOaoi6jrim+cP7lGgWZdt5ykg3HHNd74X8cvoCr5ed3TPpXmvnLnpSmY9s0tCuVns+rfGLVby3aFbhtuMDk151qviK6vp2kklznnk5rnBMQMZP401nyD0pXDlZZa6aRyWao2lPrVbcR1prPn3pklmKeNJMsM81c+324XG0ZrFYjPSo2Ye9F0gsbTX0eflFOW5MnHHNYO8DknA9Samt53LkRozbeTjnH1qeYdjUkXPFVZYSAT6Ui6gFHI5pj3gkB7UcwiByR3qBmbHWnyOCetRkjB5FZ3HYbuPqaTe/QE0bh7Um9ajmZXIyVXlxjcalS6ki4DGq6t70yQmjmYWNIai+DuepYrsMRuzWICTwGq7pyl71A33dwzVxdxG/Db3F2uEU49hzW5pnge81LdsQhVGQMV3vgXQ9OuLdTMEBwDzXq+kWuiaXuDmI7l7kCqA8j1fUbPxBrsyqwCkkcmvP/GnhuCH5o2y31qHXIdS8PeJ5YVY/fNb8VjPfeHU1G+Y48wD5u4HJ/Ssyjz2fSzrfjXS/DCHbb2SNc3OOhCjcc/gK4u5aN7yZ4V2oXOB/sg4Br1Lwmhh8A/ELx/KuJHVtLtWb1Y84/lXkynLAg9OP60rASKxz71ZhnaPrVPOGpd5pNpCuaX2tyDwfzqtLIzAk+lVxKwp5kLIeO1TcZDYr8jN/ebirh4FVLIj7Mh7ZJqyzUFFYsTbSAdjzU68tk9wMVXH+ouPY1YTlVI9KAI71GawmCjJIJpmnf8AILhH+z/WrMvNu4/2TVXSznTF9sr+tBJalYCMmvQvhjdSSR31rJdCOKIb0BbGK87mGYcEcY70W/2gy7IJXg3D5tpxuHpQC0PcdM8f+FLHWINK1OdLi6Z9ttcBN3lknGCccV6Uuo30+k3llb/ZzO8JMKzoGAJHykj64r491HRdWtYLfxCmm3MdkZtqXIjbYZFPTd0zntW5J8QvGl5r39pJqDW0hgEDIOAQBgGqWhfMdL8KPitqHwq+JeqLqlqt1ZXrkX1vFhdzDPK1n/Er4g6j8QPHMuqAy21n/qbeJGwRGOQT9elcFeGQahBdzv5kszFpJD3NXYsCRCOeOlO5Nzv9LOdIgAAwoxyOtXD6dzWdo8pOkjjgVfDk84rMRBeELPauDx5m38+KtEY61U1PC2yuP4ZFYfnVzIZQfUA0wEHWnHpTR1p1OLAjlww2Howwa4PRt1r4h1C0PG19w+ld3NlSCeOa424j+z/EHaD8s8Zb64pgW/Ec5bTGyfvkLWn4dP8Aodwo7OB+OKwtYfzri1tweWcHH41ueGWBtLphzmc4/LFArm4nKkd8VDJueJQBk+YCvvg05pBFlycDOD7UsIkN4iKRuEq7fzqhnTal/wAS7xZHeYO2e1DlcZ3EDniu1stP8TePPDmlRa/eCy8PwxL5GnW7HdcYPJlYdvasLxB4dktbXQdQeV5Z54WDk9FB4r1/4X2kM/wx0q5lIZlVlOeTw1K5RneI/CVtpvwrdrG3SGW3HmIIxjG0Z/pXc3OmQeL/AIaQxP8AO09skiSHs22jxNcaX/wi2oW813bKGgfarSAEnae1VPBPiCxh8C6TC7ceSAWB4XrjPtRcWp8t+I9Ll0Hxg6TAKk4aGRCOjr0NRWCMQ6AchsD616r8eNIsbi3bVNMxLKgErtEMhWHPJFeX6UVkhWdTuDDdkeuP8aLCHX3yyWE6nIMkkefY8ivR/hPeyWumePoAfll0aFsepLOK831cMfDtk8Qy32jA/wC+a67wFdrbweIZBnE9rbWx9wXakBzfxw8Waj4j8M2QijlaEWsLzJCpIZ9p3SSY9hxWF+zlqkq+I9Z0a5uDGt3psoiycfvFBZce+cVveIrqfSvCl9pUbxLLflLQlhklD8x/LpXnfhC1k0X4jnUdshWylVto6HkHioU9bM61hKkqTrLY+1dY8TPYfGn4beMI2+TUbRIZz2KkkHNfSPi3S4dd+H2t6S4DLcWUqKfXKEiviPxTrkeqfBrwpqtmQr6bqM1uCDyMsJAPyr7a8I6nHrngTSdQBylzZxs59eMGtG7nEeY/AzX01b4X6b4c1PEob7VpUin/AGASB+pr4S8baO/hr4ka3oMmQ1ldSRLkYyA25f0r6T0TWbjwL448VQiQxwaN4nt7kK3aOcgN+GCa81/a10hNN+PU+qWqFItWtI7tPQtgZpAeG6gS+oPPnBkAc8dTVbLZ61t6lFFceEtL1CIYcPJbSEd9uGU/iCKxO9UA5ZyDzT1u8PjkZquepNNx84PancC/9q/2mpwuzgDec1SyD0NLnmi4F37U/wDz1qSOeZiMMetZ+T6LT0nZOcVegGyi3DYPmmp1a4X+MmsuG+fFTf2g/eq5gLrs7n5uKFUY4bms170uetOSc5GWquYk2oC6jhv1rStrmRCPnNc0twVOVPSrkN+ccnmjQDqY79um6t600bxBdaNJq8OlXctjEpd7jyiVUDvmuFgvMnDEDNd8Pix4xfwE3g5dW26Ts2mFIwu4dCCR14p3Ax5LlXOGUVVlihkyeKpI0kj55wa0LayaQglj1pgVfsMbcFaY2irI3y1sG28v3qzbmNB82OKVgOdPh7APWoDohyVJrq5rqPBxisq4uWDErik42A5a9014H+UE4rPbKkg8Guiu7x9/Kg1lPZ3N7MWji6dgKVh8zM/f2xRuNTT28lu22RCp96rk8GixHNIdu96Mmodxo3HP/wBekO7JGJqIvgdaRnNRM3OKHKxVhxcmmEnNBIApm73rCbuzS6H7gOcZ9vWuk0nxtd6L4KvtA0/TtPWS/bFzevFvlKHgqCenHpXL7jSDrRcybsP37pGYjknrTt+Byai6U0tk4zRdgWBhhyad5KnjHWmQQhyPm710NhpMU2GZ6vlHcwDbIBnnPamrbs7bQK7F9Ft9uQQcVFHpUaS5wOtXyILs5xNMlb7qk0raPdYz5Y/OuvSOGEcqKm+126pgxrS5UPmOAl064jPK4/Ci1MkNwo3fxCusvpYGUsENctdkecXXgD0oUbAe36Pc6fZ+BRdpej7UV+4G56VkHWtavmJR22Dpk15ZaXsysFErBO4Jr0fw94itbfTwkoVyB6UAeu+P/h3DdaodQjVCc7sCvIPiRrqaN4V/seJQjQwHJHBy/wAuf1r1xfidYanZlWwGOQAT3r5p+JmpjWvFU8cRzFI4QfQGsrlHSeJiNA/ZG8NaP0uNVu3vJj3IB4zXjSDA5r1r4zXSLpXhHR1YFbawJAHQfN/9avKMCi5LdhpBJpQDkUtHSocbiuNYEMVHUUoJCHPpTUO6d/wqRwDExHoanlKuR2P/AB5R/T+tWD901DZjFhD67f61M33D9KosgjOEvF6jGamiJ2IPaoosfaLlP7y5H5VLCV8hTnnOKdgJSNykevFZ+kt/oci5xtZq0fcVm6aClxdRfdw/FIk9D8TXvhx/BNhDp8EDXuwb5FPf3q9oPgjQ7vw5DqX9szPOxHmxqBgDuOen1rzsowt5YFVBFKwJGPmB9c16B8M/sEVrfvczqpPIjlfAAHWgqx7NrN1Z6l+z1d+BLTTHuftMsUemxgACO4ZwPNLe+a+YdV0q/wBB1q60jV7U2l3aN5ckXvjNfUXwY8QaN4qmk0E6XutbS+w87SfeGeNp/wAmvMPjv4XPhL4+319Bpt7LpbNFcP8AaMyZ5GVZvTFUVynjGsWlzbQw/aYJISSGXeuMg9x7VJGSRGew7/jXdfEfx9Y+L9R0S/t/D1vDaaaiRtCTjzRkcH2rjL+8hvtZuL+3s47OKZy4hjOVXPYUrmZ2GhtnSjjsea0YpN0TH0bBrG8OPmykU+orStWJu5ouwINMCTUlzpsh/u81PCcwKf8AZFR3g3Wcy+qn+VNspA9lEc9RUgWR1p3Tmm96dkUkwIrkFrU464zXIa78urabdrxz5bN9TXZsNyFT0xXHazHv04gctBJ5g/DmregFGSX7R4oYg5WGMn8cV0vhUZ0MP/fdjmuItpCNPvNR3fM3yiu28KnGhxKey5/GgVjQ1VmTTXKjlSDWrpStN4gsVC/fmjY/QkDNUpIxcFIepfPH0qXTL6Ky1PTLu4lCoGXdn0VqXMM9s8YyKnhKKbAUWqKiOR1PoPWuaXxz4d8NfDmyufEviG7jiCsLXSdObEsh7+YR0z9a8q134r6h4t8dRWVoWg0izjIiiB+8R/Ea8v1JbnVPEc8zyM4DED/ZHpSlKyuXTi5yUUeq638btPv7OeLSfB0Uds2VE11cyvK2eMnnAra+GnjrRLmWOPW7a/t4ztVfssrMigeo64zXJ23wlk1D4Gy+NbDxPpsjWkgFzpecTID0bnr+GaZ8MPhB4t8cXV2/hnUobWe0IZ43k2kj2zxUqom7I3eHqRTlJH21qemaTr3w6dYfJFtLB+7Zl2A/L3PUmvlrTIWs9Pnt5Mf6NO8PAx34r3f4f/DvxBDYRnxvqGqXMloQsdq06+Rx3AXOfxrzX4j6b/ZXjrxItvEFjN5HIqrwDkAYH0rZWZg42MG0tDfaZaWzno0hPsQho0CeR449PgbbNcT/ADgdgBgfqTWp4aVGtrmVfmMVtLtwP4n+Vf0NbHwm8G3V/rN7qkqYgiZlDsO/fFKxNjq7b4H33xQ8GXOqaQ6w6rp18zW6P0mUDDL+WazfDn7P3i/VL3Wba3ez064jiUGC+Qq8sg7IfQ19afCmwi0rQ/KRQu4s59yT/hXot/pGn6lblb2ySXeME/x/nWMoa3O6ONlCl7F7H5paVNcyfCnxLoVxayRPpmopdFShCK+4pIAe/AFfaH7PWqf2r8DNMDsWa1LQHHJwBmrurfs9+F7nw7qOk6Rc3OnQ3pLOP9aM7s556Va+HPwx1r4a+HZtI0/WLbUIXkMi/aY2BBP0FaXPOuj5++LmjmL4jfEiNd22/wDD8WoLgc74nIyPcYNcZ8epU8Y/s9fD3x8u1po43024PUgr0BPrivo7xp8K/EviDxRc6m11o8KyaRc6XtLkFvMLbW9sbs18/a94U1vw9+z74v8AhrrzwS3ekyR61ZvDJuVo2J34/AGmVY+d7T5/AmqQj/lhcxTAf3QQFP8AIVh4wxzXQeHk+0aLr8Lf8+fmY91bP+FY21STn2p3FYgwKNvtT2XBpBk9KLiNKx0O6vbYzxJ8g9KzpozFM0ZP3Tg1v6brt1YWZtowpVhg1nTIJp3lYjLHNFwM4c9KdsbPStKK3hBGasCGLqAM1olcVzI8mXryPwo8iXHQ10cJjCgMgNW0itHHKKKrkQXOQ8qQdjT1WT0auqe1tPamraWpcDPeiwjAiidhjB5rSt9KeRN2SDWullbjpirsKrEoVSDVWAw10ucMMO1aVrYugyz1fMyqckLxUM1xu5UYFMCeNQn8Qq3HeCNeMViNcMDwDSfaJKoDWl1A561AdQbpms1pWIJNQmXPQUrgaxuwep5qNpdxzkVkNKc96kjkyOc0m7gW5AjvyK1tMure0X5oyT9KyYIy3fFaESIoCkigCvqSLfXLOEAX3FYlxp4UnaDXVkQlcZHFQP5CnJAOKdgONexnzlUYj6VC9tcJyYsAda7Rrm3AOVxWbdyRSZCjOR0qbDucswOahbINatxArN8qVVks5CMiNz9BWTjcLlE5pKsm0dfvKR9aZ5K56nihwuTYhowfSr8NuHIIFXFsoyORRyDepiiMsPuGnpatjOw1qmARHITIqVGTGCoFPlAyVMkRwENX7a/njTAyKtbIG7CgRwgcYqrASw6rLwGOamGpkEnFZkqLu+U1XcuM81YGw9+ZATuqnJdEHJNZpnK9jSCZWYdakdjp4bi2k03GzLn26Vh32l3ab5miIQ85xX0b8K/hl4R8QfCafWLq7jS9jVnAZwDwM1534u1bSbe2m0qJEZo2KbxQM8jEZBwuc1ahuLmBMYIH0Na+hW1tqOvwwykKjNg/nXs+rfD/AMMWmiWc6XCF5MZGfapA858caRLoniO6FmHgiycJn7uBXndhC+p+L9PtZCX33MYY+xYf0r1Px/rq61qt1LEuBg5xXK/CvRzq3xh0iFhuT7Qzfgi5/nWVijN+LxZfH0Vm2cWttGgBPTIYn+lcFXe/GU/8Xq1iHr5LKg9sLXBUWIkFIfumloPSmIhhb/SJPwqY8Qv9DVe25aYnruxVhuYnUddpqLFBaH/QovZf61KfumoLMg2UeP7v9asUjQrrxqcg9U4p0BBiAHZuaQ/LqcLHoykGkteDKp/heqAuAZGOhNL9hsIYlvotSWW6uHPmWYUgoB/FnGKTGR359Ky7kiLXIZwAvmLgkdqkk1CCFJ6VPplrbXOs2sWotc2+nvMiXE8QOFQsAxyPbNQqsskyxRxF3Y4CgE5/Kva/DmlvY+Crazu7O2ExOXQ4LEH2oKjqetaRF8K/DPg1D8OhBNqZ2SSLFPvZ+PvEdjWV8S/H8emfBq/n13SZL2/1aE20aypuwSpCnPbHWvKNW1fUfDGrSaF4Y0j/AInWoIqwPAvzHPt0r1vw54Ebxv8AAu70v4jPqMfiWMu1vGcL5bAfIfQjvxVG90fLDeJdDfwZNplzpwtrxQQpUZBJ965vOY1KDb3r1r4n/s+a/wCAPCumeJ9b1KG4iuxtMceMRtngHHU49K8mVcW7J3U8fSpOdqx1/hl8mRM9hWxIfJ1ZCD8sikmsHws2b0DPDIc1s6lmKOC4z91sGqEX2+aJg3cVU01sWaA/wkr+Rq3H88MbHjIzVC1O2GZR/BOfypWFc1aO9ImGQH2palpoY4EA81zN6qpqMqSfdbqK6Sue11GW43KOWHFU3cDkNTh+zacLJeC83zAfWu58PRhNPiboAmMVxmtr5Wo219ndG2T+IFdxof8AyBY3PG75hTA3tKg87xFAjAFQrnr7Vwvim7Y6LamBtoLsA3TgmurXxTo2kadqL23mTaq6G3G4fKgx1FVfD3hiLxVr+iaRcqxhVTLOF9BzipA890C1ubXV2keB0gKSESspAYAZPJrd8J6cuoXZKxByznIPQ/jX0h40+F8WuwWvhbSvKtJI7D5GC45dioyfwNeDaHp+p+DvGr+HtbheCeFyqErgSDPUHoaxxKbjoe/w9CnPFRVTY7DQ/B8Hny2cyYBz8qMQrjHGR3/GvUfgpYL4b+LtokuI4dRWSwlzwGYD5T+Zqvo1iboxXkMDs6qNwUZIHrXW2Wg67c6zpkml6RcTTJdxSRsEIxhwSc15VHnUz9YzXL8ujg5crXMe03KGG6kikYfKxTr19vevGfi9o1tNqWkR26hr69ul346sPf8ACvZfEh13SdTe51nSFtbScoEkicuSSMcjtXE+LLNrzxNpdza2yNcxRu8THs7fKM/Qc17cT8PnH3mlseO+CdEu10HVrryc/vjaW4IxuYnAI+hr3nwr4ft9C8L2mlxIoKLmV+7k85pui+H7LS7CCExK7xEyZPTeepxW6rZzjqec1poS4WO08L3yWpRHGxARzXeL4hsVgLGXNeMwXbxcbjUwvXYH963I6UJcw1FPc9Sv/GVjbx/uwXP1rmdR8c6ldAx2v7lemR1rkRIZPvHNPzUOyGoJlie+u7uQtLcSFj1ya8k8bSwX3x2stBmfcNT0K5sZAOhLhyma9UAII9TXzv8AEvWzo/7TWnXLHDWE1gw+jNlh+RFMiWh4Bo5XT01+GbhjaPCM92LYH6A1gr05611HiyyMHjnWYkb92Lp8AcfKTkfzrBktyOgoMrlGQ5OKEYJweakeH5qY0YHOaBDvPbPAo896iwaOlAE4uGA61LHeFcDOapZFGa0UrCsbcd0CoBNWFdW58zH41zyyMD1qQXDjsKrnCx0O7nKyBqesi45wKwY7sjqTUwvBkUcwWNxJip+U5qQ3bgdaxVvlyBUhvFxVcwWNP7SzH71L5xz96sxblSOBS+f6U07hY0XmHrUXnmqgmz1NO389aq4iz55pPNY8YqAkAZzTTIMHmpugLCtl8E1YTaoySKzt7cbQSx/hHX8qbJcPHgOpVvQ0XQ7GuLnYODSHUNvUmsb7afWmm43HrRcLGz/aZ9aY18z/AP66yt5INRl3HQ1Vwsaj3BY43cU5CpGRzWWs3HJ5qeK5O3NTdBY1ookcZYV6p4D+BXjLx3YDUdLsYYLLAKzXLhA/0yRmvKtJu4Dqlqty2ITMgfHXbuGf0r6p+J/xsk8HQR/Dzwj5VskNpGk11H/DuTOF9+eopcwWPnbWvDq6Vql3p1wIzNbyGN9nKkjriudl02HzCQAK09R1kzSySPKWkkYs7Mclie9YsmofMcnrTugsTJaRoOKlEK4qj9uX+/Ui3vuKLoLE8kKkcVSlgG7jIqyLpT1IqUSxn5iM49BmjmS3GotuxkPBIQWUnioGkmj7Gur1LSNX0qwtrrUtLmtra6TzYJHHDr6+341hyywMegIpKom7IupScFqZv2hu+ahaVy2cHFah+zFT8lRkW2Ogp3RnYyXkYnhab5jDgjFX5RGM4Aqi6fMSOc1m5WGall4o1vTrNrWyvpoYm4Kq2AazXubiWXfK+4k7mLHJzUex/SmkMDgip52BLb3E1tKJomKuD61syeK9UmjEc9zI6r93msLB9KSquB7pd/DudNA1S/fIMMLydPRSaq/ATSFj+JXhyeQZee2upBjuRkV694g1yyPgrWrZNu57KUcf7hrzX4NXCJ4z8HSRknFtPGx9C2f61BR4f8Vpzc/GrxHNnj7Wy/lxXH10XjyUz/E7X5c5DX0pB/4FXO0CauFB6UUh6GgmxBakZl/66H+VWQR83+6aq2n35faQ/wAqt4AVvXFSVYgsf+POMfh+tW+/NUbFs26gdmOavVJVyrduEMcmfunBqSNSt/MvYgGm3ce+0k45HIpY3Blhcnl05/CncLls/cx3rO1UbEguAuRG4zjvz0rR7VW1BN9hLjnaNw/AUhG54Xm1G38U2d3plm93PHIpZShZQCR19q9O8R+CvGWq+OV1vw3eQxzywgPGXwgbHQAmuW+G/j7RtA8Pw2V1pztcPIFMwOAQTj5j6V7Tb3PhqG8W2t/EEEDy2xdMS55xnOe386ConznD4h8TeEviHbaxLMz6rpcwYGdwenVR7E8V9xaPrFv4u+E1n441m/s9JjuYAxWOTgOOuWPc+lfB77L7xu8VzJLcCe7aNnHzFlLYyK2fHmh674d06PSbLV7x9FmHnR2xlJRWI5BHbFO5R7P+0l4luZ/Dvh7R7TW0uNNZWc26MJMnscivmMtiV1yPzqa2nnurSLzZppSgIC7iwUDsPSunl+G+vHwVH4igjM3mOALVFy+0nrRYTRR8NSbdRTB4xXVanH5mnsoHQZrjtLjm0/WIobqCSCRX2MkilSCOcYNd3NF5tqwPGV4ouQU9PmMmnq2eU4NQQcX13H2OXH5VFpshivJLbtnpUpGNafsGX86ZJoWcm+CNvUHNWc+1ZunPhZYz1R9taIBoepQdDmsvXI91tG+3nOD7ZrVPSqeqIH05/Uc0rAcVf2wu/DlzEfvwSAr64rqLSQ2vhWA7clUzjueKxLV1GsGNhmOdDkH1rsvD+jSarrGnxhsDft29utMDzbw/HdXlxqN5OpGAGCsp4Oa90+C//Iz6vqEUS3D2VnHGsORkljhjj2FanxL0HTNK8K2sdrYRQzyuCzQjDELzXH+H/h1rNtol/wCJ77Vb3RpluRaKsJ2mUEKRnHs6/n7GlYLH1etrbN41nvvMVUijiHzcYVVOOvuxrl/iZ4V8PeOdJjsrW0e61uRwthPaL86MeBk9MZx3qTQorTwRHaafftc6xNbIkl3c3DEgluQCfQV1fjSfQfGWk6ZdaHqN3prRjAFkfKA/vAnAJpvU2pSlGSlF2OV0mHR/hBPpmh+I/E9v5iwt9pBHmzSbRuC/LnHpg10d58SdZ8X2lnD4cs7rwzYwkg3KBfNuB2OD0BrlNI8CaFp0rXMsP2y8k+Zrm7JmfJPq1dRBAsRG1SuOAfb2HYVCil0PTeJrVLc8nobsWtavd6KdO1TVbi9BHDTqpOfXIFQ6ZD5Voslw5lnBI3nsOwqvFgA/pV6D+NR04IprQ55RSuXUcHoasR9KqRg8Vbj6UGMh/enJTactWnYxkyZGA4JqZRkjmqtWImBUAmspFxZdsozNqkMYGQWH86+S/jir3Hx98VtET5lpPFGuP9hFIr6002ZYNWt3fJQMM4+tfNPxe0mbSvj34umu4WaDUY0u4JcdVKhev1Bq07mdTQ8m1gR32s3d86czSbunsMVJpng3WfEEEz6PpU92sIzKYE3bPrWxYaTbXto0skjL1Bx2rrfh74z174WeJpdS0vy7yyuF2XNm/SQev1xV8pieI6nps1hdNBcQSQuOqyqVP61mPGK9S+MPjK6+IfjQ682iW+mIIgght14OO5968xkBVsMCKVgK+0U1o6sBRTWAzSAr+XQU+U1YCZ6UFGweaLAUsHPSlIIFWdnvTXQbeKqw7EC8Cgt2zShTu6UMuDUiEBYHOad5r02jIp3AsRzNVhXzxmqIYDpUqOSRVRlbcC+g7g0/nPU1TEzDoaX7Q/8AerTnQcpc+b1oxz1NVDctjpSC6YMDildD5T60+A3gX4a2PguTxj40ntLi4x8kErgkAc9K+efihqOk6n8SdTutCto4LEyFY0QcAA1zSanefZzCtzKqHjYGOKSOLdnL4/rRoIpbgD92ngnIwB+VakVjG/JYGrC2UI54o0AyFLZwRT+R2rW+zRe1Ma2iIOCKu4tTLjdYrqOV41cI4Yo3RsHOD9al1O+hv9WmvILCKyikO9YI2JEZxjH40XFpz8pJqv8AZJPQ1m9BkRlk/hcqexHatG78QX+oXcl1ezvLM+Mu3U4GBVI27r1pvljNRqA2W9dzkk1GLpsYzmpDEhOKDagDNHMwI/tDAjOacbsg01oG9aiMJzn3o5mBfhugeSCa6TwjYNrnjGx0sZKySqXAPYEZ/SuORtvtjnNfQP7N/hFtRk17xneoFttNgNrBlfvyuuOvqMioqO50YSzqK5X+L2oy6l4Ps4WVlGlwpAoLcY3t/wDFfpXh63HPAzX0D8UdNEfw91O4KfMu0n/vqvnQGQEArjNZYa6ep6+fqClDkL63IPBp3mRngCqbQ3US+ZJGwX1NNEzeldHMzwCd9pbAbmkC+uKqNKd3Wm+dg0mrgXyFIxUL7VYd6rCd80hlJ60gJ2dc4FQkktTC3PFIC+aqw7H2XrHw8ni8P6o5kJxay8evyGvMPgpYvBeaLeMSQhcIT6ZIr2688bR3EGoWkuFEkLoM+6kV5p8O40j8I6NPHgMkhzj0Ln/A0DPlrxVJv8d6wxPJvJP51kVe8QNv8Yam573ch/U1RoFcKQ/dNLRQIrWvEk4/6aH+VXMdD2xVW3GLi4Xvuz+GKt9YxipKKOmnPmr/AHXOa0KzbH5b24T/AGs1pVI7CMMqR6iqdod0LKT80b/pV0Zzx1rNi/d6vNEed4yKAsagI2ih08yNk/vAimRk7cDn1qXJHI60BYzbBj5LQnHysRV2YloCS7BgMAg8gVRjxDrM8eeDg4q+eOtK6T1Kgub4SlGXicFXKMCGVweldpo934j8eXFj4UubsLaNMN920ZIiXIH3h39jXMNpl7GvmtazCJuVcocV7D8I/HWi6Zo8nhLWbW3jWZsxXhXox4+c+opc6NHSqL4o2OiKeCPCulHw/oegRrd7Q39pagoWOfsSC2MfjWo+uHwx8NpPF0slvcW0SgJDG6kMSeAMds1nS+ItA1LxFe+CL+yXULCI7kv4BvG0/wANePeKfA/iGOa+fTEmfRvOMiWwmJ2gdPlzSdaKO6OXV5U3OMbmRrOvXHiHxRNr10qxyzSeYyL0HpXZwyCWyjkJ4KivNIkJhQFGBI5zxjtXbaJdibTljP8ACMZqr3V0ebOnKLsyvcE2utFhxkirc7/8TGFx0ZCM+9QazERNFIB16moZLjdBbsT8yMM/TNWZF+2by9XuIl5DHd+lasZypzWKx8vXYXB/1qEfjitaFsdaNR3Jj0qG5UtbSAjtxU2aQgMpB7iqshnEmB5bu3WDPmKxGB1z6V6Z8OriJfFdk0x3Kcrhjjk8V51du1jqJuI/vwzeYB7da7WeF9I1621KxwIblVvYCegP8S0rAe++H4vD+s/ElrvxC3nWOjYMNgAWa6uDjC/7oyM1qavbxat4ysNDmij8iDdfXSDoXbgcfTA/CovhpFBbfDqHxDNtaa7aW83soLAHPy57cAVo+ELSS4a98QXOHe/kIRj1WMdP1osaGq9nNfW2p2F9h4P3TpIoAJTIBDevFLDbxQQJBAqxxrwFC9K04UYtdc/eh/k1VxHmkbQSIfLwalRckU4R/MPrVhYgOcUrM3U7hHGcdKvW6fN+GKhjXirEZ2sPrRZkOVywq46VOnAqAE4/GpFNPlMea7sTds0ITmgH5TSqDSuRIfUqHHWounNLk4Bx+dS1ccGWgMPzwB1ry74+B9Q0bSfJgBuLa2eaR1BysR4G4/WvSPDt7ZeIfFz+HtPl8+4hwZ3U5VPbPSvF/iN48iTxh410qWIsJETTbYY+4qnJb2rSCJqnjUF1cW8RRGO3PNS/2jOfv8iofPjVCpxk0hmjIxxXRZGFx886Tr8wzWRd6PBcEujAE9qvPJFnAFNBG4bc0uVBc5u60kwKxByAKzWhwa6u8ileNhjNYM8LJJyhrKULbDKBXHY0hBIxVohs4HApNnuKnlYFTyj70eTx3q1hvQUuG7ilcoo+Uc4wfypGgH41fWNN3Oac0SeoquUkyzF2ppg44NaTRLjiozHwaNAM/wAlwetPAYHrVnaKTy88CoauBDg0VIYWx6U3ym/vUWZQ2jin+S1HktStICPcRyO1X7rT9X0/TbfUbq0nitrrPkzOhCSY9D3qnswe4rofEPi/VfEXh7RNFvSq2mjwGC3jj6HPViPWruxWMKPUJF4zUo1J8/eqkUwKZtOelFx2Rpf2gG6kij7WDwGqgIWIyAaDFIvUEVXOwNeK8VVwwBqT7amPuCsZI39TVmOJ2QgYyfXpScmySS4lV2ySF9jUS/MMgZrtvh/4K0fxnqd1o13rx0jUym6xkmXdA/HSQ9vr2pPFPw48U+C7mRNZ0mZLdThbyBd8Mo/vBhnFHMPkla5xiod2cc1K+4R5OMVYMQAOM5Az1q7pPh/XPEN+LXRNIvb9+Btt4i3J6c9BSsOxhNyf61A5G0rnk16dqHwT8c6TpC32sWltY7+VikuA0v4qK841CzudPvns7qLbKpzkdxURmnob/VKqh7RrQ7f4PeAI/iJ8TIdGuy0enWyteXrjjESc4/HGK+zdH0vT9E+EFpp2m2sVrHqFzJevGq4+UsQuffEY/OvEf2dtGl0r4MeKfFcuBPqkgsIG7hVGWx9SQPxr3/VIDCY7IcLbQpCoHbCAn9SaHG5NH3Xc8Z+L2mKnwf16UDlIt3/j1fI9nKkd1HLNygIyK+2fi3Ar/BXxLxkraMw98Zr4bTduz074pxjZ6GuLrOpJN9D07xH4j8N3ngmGztLdRchcEgc5xXm7/OflpMseMGnIjY6VVjjIWjPrSbWA6Zq4LcknOcigwAYyevIAouBSwaOlW/KGDgVE0YojqPQhBGafgml2gGnqOKYXPdNa8VLdIrQDayrg471tfDuRpfhzHIgy8cksYAPdWbH864ay0HUb7DwRkrnkgV1/wmZ1t9X0W4ystpd7ivoGVT/PNK4XPmDU3L67dkg5M7kn/gVV8YrY8YWxsPH+r2eNvlXjpj071jEnNFwsLQRkYFFHTmmIqQ5F9cZPUAiryE7RVJVI1Jx6xirqdKkqOrKMAMevzqe65xWjWfKdmuRydnXBNaGeM0rFBnHPpWXfZjvVnHBrUqjqPO0gcdKLAWrdwUBz1GasHpxWbZSFH8k9U6e4NaQPzDHNIVyheKI9ShmHRxgmrUSZTzCc81W1VGfTsoOUbINS28qyadHt69zWVTWJ6GB5VJtmvpniDU9JuDJDM8sR+VoJMOrL3AB6Vqala6dq9omr6IDH5rhJ7bj5Hz1xXLoWaRVTliQBj1rpNI0nVtN1CG+NuVtGIaTBB/Ouar7iuj38tm8TLkqRuibxDrn/AAj+mwaBpMvlTsoa4nHDEntmqHgnxJq1v4utVmu5ZY5ZFSRHckEEgVa1exj1Kz1K4ntCl6svnRuw+8uPuim+CvDtzqPiKK5CiK3tmWRpTwMg5x+lc/PFrXc9X6viFiVCCtEp+MLWOy8c6lbQcRhgw5wACM1LoUpXy2JwhGK7fxL4Fi13xFdXun65Zvcvj9wTy3FcLb2N3p001rdRMs8DYII4xnqK7cJVi42Pns+y6pSqua2NzVYw9kG7isJ2Pk7T2roHP2jSHYc/LWC64BBrrPmrFu6m8uKwuuoEm0n68VuRkAq2eCM1zcuZ/CshHLxtkCtXTrpZ9PiYc8AZqriNYDvmnZFRoSUFO71mUc1rUYj1JyeAy5HvXU6TcNrPgmwtsjzrCdoDn8x+FYHiNAFgmHPODT/Ccz2s92qtlHUSY/2l5/WruB7T8PNYu9R8PXHgwTMJnuNoY9FiJy2Pp0r3i0tYrSxitIRiOIBF9wB1/OvAvBdm3hnXfDviKYnydUZonyPuluAa+g1ORgHkHH44zT1LuSwKN03/AFyYfrmolQVJG2GYDqVNNHUVJSdg2YNSqmRTalT7oFVF3NYyFVcEVMqjePrUfQ1KnqaqwiXBpykDrTMmkyc0uYyUtblpWBHWpFIxUEZGKlB+Ws7DauSdRXPeJ59Znt/7I0WN4pLgES3TdIweMj3rfU8UvQcjjsAe9IcCv8ItEsfA2oNHBumlu2BmuW5Z2JrwL9orQ20D49apIhPkajGt6q+hbK/0NfTHhy18/XbeFe7Bs/jXz1+0XqS6z8fdSjALLZQJaj6jJP8AM1pT1IqvseGvI/UA0zzJfetlrRGO3A54p0ekhmABBye9b2MdDPtoZHb5yR9eK04YVQAtiu6+H3w01jxrrP2LS7cZUZedz8q12njv4D6/4P8ADk+rXU9tNbxKC7JJ938KLoLHixWJuCBVS4srdzwoqOe68u7aIHhaaLzJ5NF0FyvLpELA44qEaIp6YrSF4oIHBqVbyMdcUXQXMn+wT61DNo5jQgNnitmTUYx0IqrJeh/xo0Kuc3PA0LbcVAVx2Nb8kSTHkCqU9mFOVqWhGQ7ODwKHb92B3q09vJnpUMkeOCOay5AK9SQqXlVQPvHFJtHbB9qFYowIyCKLAelL8GvEkvgMeKoHiltypOwEEgYz615w0LJM8UmMqSDkY6V2OmfFHxLpnhx9FS8k+ykEbM8Yrj5rwTXEkrZZnbcSauw7j47cOODTjahQST0qv9pZfu/KPSmtdOeM0m0guSNGtRMgpjTN1pBMW6ildBcCBuxTto9BSLySTTwhOMGoEWrfZtwVFPmhVxwMUkMD9MEe9acFqQB5hwD3NBRmx2ZzjuParsdoFXJIA9cZrsvC3w+8WeMdVistA0O5uWcgGQpsjXJxks2Bj6Gvqn4b/so6Lozxa149uI9UuQocWS8Qxkc8+tK4WPnH4T6DrFt4rTxO/h25uNFtkK3F1JD+7QdznvxX09BdpNYgDy7m1dfuSKJI5AegAPAA9q7zxd4o0Dwz4eOh6Ha2fmOnliKOEeUq4xyvQ187waxqHgq/kkufOvNAnlLjYN0tozHn5Rzs+namacz2Lfib4O+CNY1iLWNO0iGwvkbzXt1kItrkg5w46qD0OK7nw/45tYrJvDGmaLaeGL2CMCS1togDIvTzFbqwpunX1tqVlHe6fdJcQSKHR1wwIP8A+o8VzHi7RYbrVNK1Bbia1uA5gS6iPzxsfuZPcZxx0qgNPxVcafbaXc6lrs+LdEJkklO4tx2J718UeLtei1/xZPe2yCO3UmOIDqwB6mvTvj7fePftFtpus2fl6LGAI57QkpOf70no3tXiDkFCQo9iOAPapVKzudDxk3D2d9D7i+GunRWnwF8DaKi83k0VxJ23F5sf+gqa9C1F9+rXDjqXIJ/T+Vcp4Ttng03wLYk4EEUb/QLGX/mTXSzNvupT6yGg5rnJ/ES3Fx8JfEUTDrp8vH4E18HBRgEemP1r748ekD4W+ISTgf2fKf8AxwivgZCSo+uPx5oFIniQMKtRxCoLcjGfTBr6E+DXwJt9ftIvFXjkvb6KrBrexHElzznnHO31qibHlPhTwJ4u8b6ilp4Y0O6v2J2s6rtRfcscCvWbr9k3x3Y+HJNTv9Z0a3nSIyfY/OLSdM444z+NfUFvq9vo2irpHhnT7bR7JMKqWqhSQO5PU14p8Zviunh3TP7ItLozandL8zK2WiHcH61ndnRQoxcvf2Pla+0W4sLUPeCOOV3YJEDyADgn8azhbcZIq3fX819fPdTSM7kkDPYdaiEx29aqF+osS4c9qexXaEdcUixcdKmL5PSmmQg8Cnc5j6i8E6lpdvpnkyopkrnfDs0Vl+0xrmmrHtg1OxS5TP8AeUc4ridK1CePUtqyMBuHFdL4ys9T8E+O/hx48uo1W1vpDau27IZCw64/rSA8k+Nmkrpvxz1SNRtW5eOYfj/+o15/MnkX0lvIPnTII9DXu37U+lpZ/ELQ9ViHF3YgZ9SGJB/I15N4901dK+Id9AF+WQJOn/A1H9OaCjntwHeg8qcelKq7uxqURjOKdxWKDtt1RPdcVeiGRVK5Gy7gc9M4zV1DgEjpSHHaxSu8LcWznjnFXR9wVT1Ef6Or+jDFWoG3QBieoGKCiTrxVW+XNvxz71apk6brVuOxpXAoyA+TFcKMEcNj0rShcNCrKc5HWqNphrZ1bkdKLSUxXBtWPU5XNIlF6SMPA0Z5BB5rIsJhGHhY52Mcj2raUndjuKwX2weItuMiSpcbqxrCbi7l12ZFEsMmQTgKDyKuR65qdvb+Q91OEPT5sita50Gwj8DWWsLcu13LLtKKMADNc9ZadPreuvaK7IqLk+9ctSnzbnuYPGyprmpux6Zomupr/h+N0+a/sh8yOBiRRWut7DqU9vBHMtvYtgS29uNrM/v7V49Fe3fh/UjPZSkSRttb0OK07TWbl9Q+3QTlZWIJU8A1y+ys7n1EM79rQVO3vLqdTr80WmeNZEsV8rytrKQTnI5rV8UmO5Ol34UK1xa/P15I71yKWl5rfiGW+up0RZWGTu6AVqa9q1tcarZ6dbSbktINm4HgnvWsVaeh5+Jqv6nP2ru2PsHyzWxPymsqdCs8inqGxipo5vJukcDqRRfr/p3mD7rAGvUsfDPQi09TMt3aH7pU/wAqTQLjbGbfOdrlais5TBrQGeJOGqC2DWfiG4ToM7wKZJ18DlmK+lWD0rPgkCyIwOd/WtDuR6dazKMvxCmdFdx1Rhis7SSzzSRIdpZMA/WtzUYRcaRPEepUn9K5nS7jbPCz/KudjH0HrVx1A+p/FWko3whjW1JEljDHcwMPbBr0Dw1qK6v4X0/UOpmgViR6gYNcX4cvRqvwmjFyAziFrd168jgD9RT/AIQaiT4cvNClYmXTLt0APXY3StR3PSkB8xv92k6EZpVI39eo4pG+9WL0L6XJM56U5GwRmmKMLk0uc9KadhJ2LBOSCKkU8VXU8CpkIrS5s2P3EHmn5BqJiM0qkkcVnymBKGIHFSJJ8wyagUnpTqRdy2GB+7zTi3y89qgjNSnkYpWEtDpfBIz4phDdQDge9fLPxA/4mHxR8TXTnDPfuNx7gDFfTXhu4Nv4itpFOMyYr5t8f2vlfFHxNGOAuoyY+hAI/mK0prWxEkcO2mAvwaPsU0f3WP1q8zSxn1qSKZn6jmuixlyn0b8BPFvhzSPA7WDyRW2pFiZpJDjeO1VPj98QrC+8EPoOnX6TXVy6tIsTbgAD3I4rwVZSoBDFfpwaTfGSScY9xkmo5CjgLqzuPPZmHU+lU5IpFPevQ5ooZAcotZV3psLAkKOlHKKxxuJRyaaztgjcea3ptPUHAFZ89iVPCmosxGcCw65zQZGAyana1cHlTVadNg5qrFCfamDDBqQTl+oqn9Ks24yRu9aYEn3iMLUE8O5sBa2IEiIBOKn8u2JyVFBF2Zd3pdguh2U1nfTTXsmftEDR4WP0we9ZL2Nyv3ga6zzrZBjYPao3kgf+Gp5UF2ce9uQcEEVGYMetdZJawS5IAz7VmXFqikgDn6VdyzBdCp5NNq9ND83So/IZhgbefaspQQ7FWnpEzHAUmr8GmSOATWlBpICfP06kHjiocbBYyYbXdjKsc+1bmj+Gb7V71bTTLC6vLhiAI4IyzZP8q9j+DXwA1f4k3v8AaeoF9P0GMjfOw2vNg9Ix6epNfWVhp/gT4U6PFpnhrSbWK5C4aQLvd2/vM3+FIrlPmrwR+yh4u1aKK+8UXVr4fsiAxRjumK9z1wDivb/D3wh+DHgLZNcxLrF6o5kuMvkj/Z6U3WPFOraxOTPcssRz+7DGsUE+YWJJz6807D5T00fEHQNItDbaDoyQqBhdiBAK5XWfGetaujRvcmCHqEi4P4mudPLVS1i5Wy0Oe6YuAiknZ97p296OUOU5fxR4q0XQopL/AFq8WGPqu5svJ9AOa+fvGvxq1fWbSbT/AA/E+n2R3KZhjzJB+PrWl4m+GXxS8dXdx4oh05byCVy0NhFcKZIU6cKSOtZvw/8AgN438datcR3ljJoenWrbbm9u1xsI6hB/EfpmiwH0H8GVaH4JaA4YFjCZCw75Zuf1rpfElnJf+FLuOAHzY4/NiAPJdPmB/EgVD4U8Op4S8IWXh6K6a7isU8pZmGN/PXFbIcE9iB1B70XKM60Om+JPC0cWp2UWoWd5Hult5h8pyu3I7givnP4gfAG68PeJbPU/DsjXXh66u0EofmS0DMNwYf3QM89q9f8Ahtr0d7FrHhtztudFv5LUqfvbM7lP5GvQY5MAp5COHUq8UnKSD0P1piuMsfKh1/S1gkV4rezlEZXkEeXtU1cGSQT1zkivOPD+rG1+M+peEbck2OnWYnhfOSqStxGfofy716EHbdmpEcj8Wbv7B8FfEE2779oYwP8AfyBXw+IwRgZ5yRivrv8AaCvmg+C1zENxNxNHCAvUjOa8U+EPwi1P4gawLy9LWfh62w11eEYEpHOyPPJPbinYHqb3wP8AhXF4kv18U+IbX/iS2r5hifgXUvb32g9T0r6lZ2ZAqgKiqERQAAAOmAOBj261Ut4rSw0230zTbRLewtUEUMAGNqj39e5rmfiB440/wL4Ul1WdlluDlLWAnG9iPT0zTJMj4r/FC28CaKYLPbNq86lYIsj90CPvMPSvkDUNRvNW1afUr6d5ridi8jucnPYD0FTa9rWoeIvENzrOpTu9xcMS2TnYOyj2rPXgUi3IcNxOKdghTwc+mKbyRgYz71uW2tWkHg680R9CsZZ55Fkjv2UiWEDqo+tMzuYeWpQM9aft56U4JntUiPWH8N31trLQqu4g9hU/xU0/xJefs/yPeGaWPR72O5gZ/wDlmGIDAfSvpWw+HiX2qm6aLHOTx0rR8ZeD7HVPhP4k8MzRhZLywkEeccSAHbQOx8XfHXxDF4r+H/w81uKQs76a8UmTwHVsfnWB8YbBf7T8Na4g41DRIHcjpvUuv9BXB3l/fPpkXh+7fMdjcSLGD/BnIP616B4l1aDxL8BvCsyqBc6TK9hJnqykAqf1NAzidN06W8IWNSzkgAAZ5r08fBDxJF4GfxRqNstlYwqSpl4Mhxngda9o/ZB+D+l+I5JPFmuos0VsQIomGQT61vftb+PoreSPwbppSKC3AyicAe1AHwvrlubfjPEb9afHhogQcggGptckFxbSE8Yy1U7Rt1mjfhSuNKxHeqWsjgZK8060O+0U56GpZlzbOPY1Xsj+6KDqDTGXD0pxGYiPUU3Bp4Hy1IGfZ5E8kY65zRLHuc4/1gOQaYreVqDZ4zU+QNR2+qkigkmtJ/MQxEbX7k96zddj8lobhRgqeTWg9vuIdTsI5qtqSSy6dIjLux0PrQUTRX91PpkVus37sENt9MVraRqUFk8k0UO66ZCuAOvFcrpUu+JkI5Fbel3aWOqJcuoZQMEYqHG5vh6/L7qKGyWe+mLxOwkbPToavWmn20bfaDFLIsZBdenTtXV6CbQzl5EBMrFlBFWdNtIbldQt3HDPj8DWfJc6/rTgtDiLmZZZd1sXSM9EDHii1ja1uUY8rJ8wycn60ahBFbatNbW7MVU4q7dxMmlaZdFcZXYfrmtYwSdzkq4ipVfvM0x8yqfapZHDWoTOWBzmq8DboVPtUlbHI3cqTArKky9QRS6kfJ1mzvB92ZdpNLcKxiIA5qLUCbjw4kuPntnB+gpXA2bWQtAyZ+YHIrbgkEtpG+ee9czZzoQk/wDsjj1ra0+Y7ntx0+8Kgdy+67oyp6EYriEPl3MkPQqzcV3OOBXEakBb+IJh0UkEfQmtIDPo74Rak19aw2bnMbhbrBP8S/KR+fNavhG6XTPj3q+nA4ivU4Hbco3D8686+DesLaeKIbZ/mEc3lkezjB/I1tXWpNZfGsaohOyHUIoSR/dchc/rWgH0WufNjGPUUjE7iaLYGWZJFLEH5hz7UHBJ+tZtXHKVlYeHJXFPUjFQE46U9DmlYIu5YUjFSRtlwB1qAMAOtTwDLMfRSaRYrk76kQgDmod2W5pzH5eKoVicH5qd3qGNuOetPDHNSMmDhacJQTgLzUWRT1YDnFAF23nMF5HIpxtYEH8a8Y+KsCwfGDVmAwt5FDdD8UwT+aH8q9eEgyCRXlXxlkRfFWhXRPzT2Ulu3/bNjg/+PGrh8REmjz2QgZGM1EjBTih3z0qEE5ya6LmdywU39GqGSNlP3qPNxxmgygdTRzBcZtb1NIWAGG5zUgcH+L9KqXDEE7aQXJPLgJyRzUclvC/QDNVfPegTtnrQIjnsiCcYNZc+mtI3zBQK2TPwec1Xkkzk44o5R3Mn+yY1UksOBWbcL5MhAHFbcxLH5WrPmtXck5qdBJtlBbkr2Ip5u2weaSW1dTUBhYdaVy9Ae4kzw1NNy/8AepjQHrk1C6HHWmI2rC/ijGJTUdzc28sxK5rGB2+tOQ5fJHH1oHY2YoLeXBI71owaZbMQdg61mWpwFO04z17VuQPtUBiRnpjr+FJu4XH/AGNFGYo92Ow5zXq3wT+DN18SNbXUdUSWHw7atmS4xj7QwP3AfTtUHwt+D+s/EHUVvtWtLyz8PQsPNmKGOS55+7H3Ax36V9bfZNW0zw5DoHhjTrDSdPgQRx+dKqt7nAPU+prGTGR+Jde07w14fh8OaAkcKQxiPEeAEAGOP615jNM1zcmSR2d2OSxOc11E/gvV3kaa51rTTIxyxM+arP4Mv/4dX01vbz+tIowNpB5pRya138K67Ep8qOGYf9MpVbP61lzWmo20jRz2U6EDn5Cf5U7mnNEMHHSql9bpexLDOP3Y5PoKke7toExc3cUJ9JG2/wA6zr3WbSJVitiLydzhYITvBJ6biMgD60xc6Fht7u41mPw7o88lm0gZ7y5Q4+yQY9R/ERnA611V9eRJY2+j6evl2Fou1AeS7d3Jz1NZGm28elaY8ARzeXLia8uCeZSei/Rac7gIccUE2HjPVOPqazda1iz0HQrrVtQ/1UCF2XBy/HCgdST0q6Hxnd0HXNecXd3/AMJ34/XT0ZjoWiyCeeU/8vMwOVH0UjmlYLkvwy8ITaTe6t401eZjquvSC4lj7Qrn5Rx3xXaa5rltomiSXk+99pxHEhyzufuge5OPp3p9zeWunabLc3kqQQRp85bjaoFcxocV34m1JPFOoxeXaJkadZsPu46yv6k9h1FMQngHwddaNqWqeKtauhLrOtSCWZB92BAMLGPccZrut5HP8qr5xnDA/MSe+eKPMC8swAHJOeg96OUDmfGXhfSvG+t6B4d164ePTTcNeXCxHDOsS7tv44x+Ndm728VnBp+mWsdjY26iOG2iAVVUd8DqT61xOl6pb634+up7ORJbXToBbiQf3yea6ee6itrd57iRYo4xud34Cj1NK4FfW9bsdC0O41TVJ/Lt4VJO445Azj8a+PPiB40v/HXi+XUrmRhaxkpbQZGEUd63/i98SpvGWtnStOcrpFq+EGf9cw/ib+leahArYGAB6d6ZL0HbBRtXPWnDmnbPapJG7MjIpADnpU8a8U8RnPXNUBWIOOlA3elW9mf4RR5Y9aVh6H6RQeJ7PT4CzMoOOlec/EnxteQW8eoWyHyc4zjg+1ef/EHxDe6dqLQB3G09jWJq/wAS01L4fJ4fltQZAc+aRzSGfLPji2+z+P8AU9i4jkkaVce/P86v/YptL8ImKZi1vqUH2qEdhIjlSB+AFafxE05xPa6iUI80FWOPyrZSyh1r9l+21IEC60jUjFnuUkwSPzNAHQfB79o7XvhVp0mmQ24ubaQdOmDXDfEL4gaj4+8Z3WuXeUM7ZC+lcW5ImIbn0NCk7h9aB2EuFLW7q3OQaqac2bMj+62KvSDKke1ZenkrcyxHpnNSM0TgqR61Us/luZFNXgme1UQfLvc9icVQF6lDAKeaaSPXrSDrUgUblQt6repp8/y3UE3QfdNJqGBKhFR3TE2yEdRzQSaY/u0hBaFozjB4psOGjD7uoFSYoKOYtGEGoSRZxyeK0d2TtB56VmX4FvrhIGA1aNuC9wmR1YY/OncqiveNG8vLqy1CJYJNvloDWxp3iZ9L2STQeaZeSfSsHWP+Q2yeiAfjikuW/wBDt8DIK9azTOifxNDbu7Fzdz3SDAkYkV1F7FHL4PiMbK7RbXwDkgVxkXNkx+tUZ7+5t508qd1V0GQD156GtLHJc7ixO61BqzVDTHLwZ3dQOKv4q9CCKUcGoLZcpPaSdJAeKtOpIPvVCVvKuEkU9CM/SpATSJ9sElq5y0D7fwNblrcGGWKY9M4asJoza+IVmUfu5xj/AIFWqpLoYwODSsOx0+coHzyecVyXiiIxXn2hVySq49yDXSaZMZ7EM3LL8pFZXieIPaB8c84qloM0PA2pGz1q0vUbjaI2P49a9Ohsnv8AwL4h8RupEqziaM+8fP8ASvDdBuPsWoJHJnypMYPsTivojw5d2lz8FdZ01WHnWttMrc9VKkg1dwPbPD9yLrSbC53ctAp+vy1bPGc+prl/hteG8+GOi3ZbLG3AP1AIrpsnkmnyg9Qp6/KOajyPUfnRkelVYFoTZ4yOauRfJYTS9ydg/rVJeYjjmrsw8vSIBkZd2J/KsmrGuhXBJ6U7cc81Ere4/Olydw7DPU8Clcm5ZjYcVMDlwoHNU/NRFyzqo7EnA/Os298WeHdMX/T9YtI2zygfefyXJpDudCAc8AnHXA6Uvc9Tg4OBXlep/G7QLWV7bStK1HUnXJ3GPyU/M4P413vgXT/EfxEskuG1K20S1ltjKFtV82UnOCCzYH4iqsRzGhf6jY6ZatPf3Udsi5yZG2+/FfP3j/xkvirxVFJZIRYWSNDAx/5aEnJb86f8SrEWuswwSXVzdPtIL3EhO5gxGcdO1cOSA6k4JUYHYVpGPUh6mkt83RuKeLsmskuSakRxkHmruiTVE5IprSNVAz46Gk+0Gq0AuGdlqJ7ktwe9VnuODVV7hiSMUtALi+ZLLsiRnb+6oyaaSysVZSGHUHqK9N+DfjDQPC51G41e2tJZjGfJaVA/OK851/Vv7X8SX2olVDyysVCLtAGaVx2KzSYHNRmTIxUeWZKryM4BxT5hFjIB60uRjtis1nkDU9ZJMgZqLDTLrpE68dfpVOS2X0qVS453UySQ0WCxB9mUjpVOewy2V7Vba4KHkVHLdgIcjHFFxmTNAUbmnQKN6jK9myTwB7+lFxOrZB9Mn6V6z8APhlF8Q/HpudaQpoOlfv7xgPlmPXyz68Co5mUWvhj8FPEfjqH+07nGk6GCM3lypXf67B1J9DjFfQfhjwD4A8BqG0/SF1TUV+9e6hiQ5/2U6Yro9c1iFoksNMiW10+1URQwR8KAO+K5yS4d+4HvUisdJceJL6SPy4pzHGP4IvkCj0AHGKzZdTuHOWuXb2Yk1k+Yx4JPFBc5qnFMqxbkuXk+85NMDEnqagDE05WqWrFRVyfzJBwsjj3VyuKkF7dqmz7VNj3cn+dVS3vTS3B5qS+UdNHBd5+1xRS57vGCarwWNraMTZ20UGTy0YwWHoak8wY4INM8xjz0xVE8sSxuyh+X5icksc1EzEHjGffpTfM4zkY+tVr+9g0/TZr+6YLDChkYn0AzQK5yHxD8R3djp8Xh/R3I1XUf3KuOfJj6M35Gtfwvo1p4Z8Kx252fIvmzSyH7xIySxrlPBWnT654pvvGepqxDN5dtG/IjjB4A/HmtHx3cXGp3dn4Ts5REboh7lgcfL/dz7igRmpJc/ErxOEkLx+GtPk6dGu3B/iP90V6THtjQRxL5QAGEXooHGBXNyap4f8C+Goft1zBZQwp8qDhpDjsO9eW+KPi7Hqcbw2mopptlk/6slppR9R0H60Aepa9460XQiIhKby7PAt4CCc+56D86831zxXrXiN/Ju7j7JZ7uLSElMj/abqTXmdx4/wBLh3R2dtPcyZ5YjCt9SeazLrxzq1xlbSCK1B4y3zEVXMK59A6B4s0Lwv4eS0CHu0h4Vc+5PJrzP4mfF+48T2cnh7RA9vZE4nuCfml9h7V5VcX19fsz3t1PP7FsL+lJE4UDjJ6AdhUWC43YQVGcA/w471IEyQMVKHUnGOad+FS5CeoiQDINSmPjpSK1O3juaZJqafoV/qduZLS3ZlTkkLxVKeJ4JmgnXawyOBXceCviFB4c0ya0ktBIXUrnHtXG63qK6jrEl6o2b2J2DpTuBUUR/wB79KftT/np+lV959KTeatJMVj6M+Lt3bT+I5Fixnd2rzez06e8udiZPpWlq99NqN+08mXLHq1dh8OdNhvdVKzYBHqKixVzzzxx4Yu5PBDxSRkPH8ysR7V5z4e1bb8JvEugt8paeGZQfUPg/wAhX1/8SvD0I8Pb4PmCrvwB1wM18W6/ZS6R4pu7NGwkrZx2IzmkMx7qMmFWHUdagQZ5Nahtnl09pVQlQOtZgIxkdKChzc1kxER60y9jWtkVmXKrHqqP0yRUAaan5eKoXSkXG4dMZFXkxgZ71BcodiNjviquA2Q+XFFKTwSAanwePfmq83Ngf9mpLV/MgVienFICC+XKBvSqszbrVcfSr96m63OKzm+Wy9eaBWNG1O6zXHOOtTgEEGqmnt/omPermcjigZz2vx7L9H7mrljl57UrzuZR+tN1+MNCkvvik0Nw15bgn7rA/rQVR3J9Tfdr8xHZhT5+dOtwevl/1qtM2/UJZT3c1Zmcm1gXHIiOalI2m/euUYFxp7Enuayb7JMOP7n9a14yBprZ7E1k3uQIm7bcfjmrucp1+gz5s4cn7wxWy74Ncp4fnH2aME/dcAfnXUsOMHqOaS1JJMgrms68j3xuvTIPNaCcx5qCVMsB0zxmqApyk3ejxzL99cHjsR1q/YzeZEkue20is7S5B5strxlX71NErWt60B5DHchpXKOh0yUxXzW54DDIqbXIw+lliPutissTbZUuVPI4NbV+BPoDuDzt3D8qYGHo1j/aln9mTC3CA+XnuRzitnT/ABPeaZp9xayuYzLbPazDnsDyayNEuPsWsRufuq4JPsa6DxlpNudP/tWIYY4SRV/jz0xVAekeGPG2raF4T0zToGXakSjB966iH4oa0i4ZImHfivGtF1aC603T4mYF4WEW0dc+9dUp4x0+taLUD0D/AIWhqeOLeH8qQfE/Vif+PWGuDXpVqCIsRgZPYVQHdp8R9bKZVYUHsta2q+MtTnubeOwulMEduoJUfekY/MB9K5bQ9Fu9Qu47S2tXmmkYKEUZPJxSfFC9sPAunjw1Y3KzeILlM3MkY+SzQj7o/wBo1i9SiDW/iz/ZMhtm1N5bgA/urZQxB9Ca5S8+Lniy5y1jGtsh6STPlj+FcAkapLuB3FzueQj5mPuauxR+ZKqsc5I4NKwrm62reItallOqa7ezIvJSNyij2rotBsbZrYN5Q3Z/1jje35msbSLMHQL+6I6SBQa6fQI/+Jf+NFhF7xXoy23hrStaVVX7V5kTBTjDKK+g/wBnO787w1Yqzn70kB47HkV5b4t0zf8As7abqG3LQao0efTIrtP2bbzdZOm75YLxfwBGKYHl3xfHl+MzB/cLD/x9v8RXmrEl69F+MDFviTqEZ6xuwPsc15vuzIRmtUySQHJwKkVH2Z2mnWlu1xOsSLuZiBj61674V+B+ueILBZlaCBWGRubJosKx41ISozz+VQGfGcmvVPiL8I9Y8D6auoXM8MkTfL8p6V47cybZSM5+lILFlrjP8VRtKo53/Ws2S4w1RNdelF7bhY1PtRB7kflSi44A7ZzWP9rNAvGzRzFWOgScbetO8xCpJIrAW9IIG3irCXQYcUWJsX5JEOcVD5mDnNRI28getW4rcOwz61QWEW4b0pzPkciri2AP3Rk9qjksyOWbb3weKT0GZk3J4qvKhdOBxjmtj+w9anUy2+lXkkeNwZYiQR7fmKhtrmzt7G+tr/TjJcyAJCWJVoGHXIrPmA56aFlbOMnIGK+1vh3pcXgr4MaV4ehUi6u0F9fSLwXZuiZ9hXyR4ZsYtQ8caZZTODvuow0fcjcD0+lfYxJcAjhVC7R6DGMUih8sjOcZyPX0poBzTSQKN3vRoOxJkZ5FOGzstQhs9DmmNNs71XMMnMi5wB+FMMqgfdx9apXOoQW0e+WZE78muU1Px3ZW5ZIF89xzkdKTVyuY7V5doySAPU1m3viDTLKPM9whI7ZryzUvF+p6hIc3Bji7KpxisKS4lkLPNLu9C5qbEnqN18QLKJttvCz54GKypvH07sfLQL7V5NqfizR9MbY8zTSjqkRrk9S8fajdK0WnxpboeATy1FxXPfz8SIdPXfqM8EY/2j/SuB8X/GfR9Ytjp0M8gtxgPsi+8c9K8WnluL2fzbuSSZz/AH2yB9KVbfA4Cj2AouFz2Gy+OUOnaUllbGUIg+XFvjFYOpfF7Up7573TIT9sIwLm4A4HsK87CNuwcflS7M9evtRcLkmqX+p63qTX+rajPd3DHO6RiQvsB2qsYkJ7Zx1IqTyjnvTth9DRcLkSgAY/lRyGBB4qQr7Umxv7tFxGvpfhzVNY0/Ub6yhRrexQTTMzBSF9uefwrNwA+PQ81NHPcQwPFbzSxK42uFcgOB6io8HcBj8aYriqfmzUpJIxTAhHUVKm3IJqGguNVWpcN6VZV48cJzQx3fw4qoq4iDovHfrTADng1NtFN2+1PkYxD0pmRT8GgpjqKSTQWPVVRc5bgitLRtSn0m9FxFKwIIOM9atWWh3uottgiLY7haS/0S804/6RDt9yOlMLHaP43/ta0itLhAwPynPPXivnb4s6Uth4jgcJgqDEx9ec/wAq9s8Iw6Y0kz6m+3ap2HHU9q4n4+6ZGfDmmaxAAVd2RiOx/wD1VIzznwTpsGrm/wBGncjzbdpoiP7yDOP0rhGQJK0eM7WKD866zw3fNpfifT71cqu/ynPbB4NcxcjGoTqO8pP86B3IdoHWs3U/l2Sd9wrTZDmqupw7rDcByOaAuSW53wqSe1JdITauRyVBIqGzcmFPyq22GUp6ilYLla3xLaPnpUGnyYneInoeKlsTiSWI9jzVNj5Gq+gLUguaV1/x7mst/wDj1APc1qzfNalh/dNZUn/Hun1oC5LpzHc0Z7c1pL0rM08j7S3uK1FBHWgLmXrvOnLjsapaPIAzuDyq5q7rHKBD0IzWZpp2Gb02mgqDsyzvOcnucmrE8mDH6CHmqw4G7tS3JJujz/yyAxUlOV9RZfk0snpk1nXJzaxjGTWlc/8AILUGqF0oGmq46g1RkT6PIUSYDovzD8K7SNy8Kt1LKDXD6SN9w8WfvoV/Eiuv0mYz6dGp/wCWZKk0RFYt27liyelOnxgY7VGv7u547mrRUOCCOtXoI5+J1t/ETjGFcZ+tbd3B5se0Y3qNy4NYupL5Wo2k+Mbsqa2I5S0McgUZxzUFCW03nxFGGCvy4963NLkaazktZOTggCsG7jMWL+I5x95BV7TrzbcxyIcB8AiqArRjFwhztDAoT6EGusv7l7vw/pES4MklwqsM9dpGf0rjrtzE0rjpHICB+Nb2it9p1zTo2JMYdnX8qvQDd1Pw2GuBfaRst7hGDbRwj/X3q9Y6yEhFtqiNZTLxlx8j/Q9K1QBgA8DvSGGCVSJoo3THRxuz+fStErASwSRzqpidZAT1U5rrvDeg3urXsUNpDvZiAOM9653QvDcFxqSx2UG2RmA2hjj8BX1/8MPBul+D/Cc/ibWwI4baEzu7DG0KNxP6VMpNDscV4qvdJ+AfwwGqQ7JvFWpRmO0jbDeSCuC2O2Pevjm/u7jU9RuNQvppZrm4lMskkhyzEnv9O1dh8UfHt98R/ibfa9cu/wBl8xobWEnIjiQ8D+tcdIrADPQ1AXIQoDADmtOwhD3sQx1IqgIgG9xXQaTAG1BBj7sZagR0thaCPwC7AcySFj/Stnw/ADpaHoC3JqIQiPwBCAOTz+taehxCLSkJGMLuoA9O1vTvN/Y9uZG+9DqKsPrmqf7M8m/xHrNgD0CTKPXnrXY6nY7P2PfKbrdXCScjuXH9K4P9nQ+V8Ybuy3bfMsj+YNOwHn3xUlM3xG1qUcqbhgPfmud8N+EbrxEJ3glCLGpJ7V3/AI28NzXPi/VmIOTO2PzriLa71nQHuYbIMgbhjjqO9WSYcjy6Nrbxq/zxNt3D19a7rRPiv4i0uFVg1CUKoxjNeX3088l9LLNne7ZJNQC5ZRgHNO4HonjH4ja94ssVsry8eVM8Ka871KwvLUh7iJo9wyNwxmlivmiuY5QcbGDYPsa0/FPi+XxBDbxPCkYhXb8oxmpuByjlsnNQsSEP0qRySaYcEEVFTXYCDcaVWYtwDTyg24ppZkXarjng8VI7kyle5qeNgMYNZ2TnqanRsDOMVcZdxGvCRvHNaduwOMc81ziXBDgg9RxWnZzsXAznntWlwOnhYbAQvPauls4Lyw8E3+uaPptvfaks22NJ/mPl46qD1PPTrXJWjGR0QkDcQM+lX/Gkko+DljcW148ctrqTYKMVwrIMdOvQ0pMCWHxhr0PifT21zX5tQtysc9zp1uGh8pC+Hj2kDPyjtXM+LfFOtweJb1bC5tDZiXMYjiA+U9mzzke9eZ65r2pvAizXtxK6kKj55UDkGtbTr7UdQ8Kw3+oW8pjM/lLOyYR/qfX61lcdj1L4W6nfa38StNtLs286I5n3mEK4Kr6jtmvqPdtyQeDivmH9ni2W58d3l0BlYLXr6Fjivpp2CQHvxRcqwpcdjTDIuMFq5691xLeUrkelZdx4uggRs4OAeKpQTGdbcahBZxGRmGFGetcPrXjp1L2+nhQf7xrltY8SXWozHa5CdhWF5jb9xwxNVYDTvdYvbyQvcTsc/wAOaoFizNnA988VUubu3tbc3E5IXGSO5+lcB4m8Q65LfGwntJtOhK7ljIw0i+o9RS5hXOs1jxfY6ZmONvtNyOPKUcD6npXDat4l1TV2IlnaOLtHFxisbOCXJHPfqT9TU0UZfGB16VFwuMETEg7QxPU96eI1x0P5VrWenvKoIHp+vSrup+Hr/SZI0vLaWEyxiVRIuNyngEfkaRNznAu1gc96m3+1TtAAeRQIQSOKAuQom45xUgiOQQKnEagYFWIrfKg/lQFyp5bHjFHkknFaBtJCD8ppiptGCOnegLlEwkMKUxHHarboDyKiPFAXEgtmcgdc1JLbLEOlaWimNbmMzDgH610Goafa6hLHHaRjcepAp3EcRsBFMWMs4UA16CPAt61pvWBunXFY03h68tJGzExA68Uh2OeMDRr04puK1LiIKnIxjrmqpC46ChOwitgUmBVjaCMYpPIGetP2ocpBs9qRhngA/lVnyV9av2NibkE8KKfMO59u/D3wZZw485VJPTFR/EvwNbyWbTW0a4HJxWPpHjaay2om73rv7S5fxFpqhyxDCjUZ80HRbiG+MKDlWyARWR8WdKvIvgzcJcJuNtPHKv4sARX0Ve+BxbaibopxnPIrhvjPZw3fwl1K1WJd5tyQR/eXn+lKwHyp4Q0KHXtB1Wxb5J1sDcQP33plv6V59MricbjuKtgn15xmvXPhZAZdSdCcf6HIpPtgivPjYLPqmqWwXDRo5B+hJosBiEHhux5zTJo/MtiuK2LWzS98N3TKCZLRhIAByQeD+VZoUkbSOpIpAYkDFIG/2Gwa00G6EOOeKzihE9xEB3zirdi4b92eMUrgQN+41soOBIuR71X1VBHcB+gI6+9WNWQxNFcr95Tg02/UT6fHMfTmkA+1l8ywK9cCqcwH2dPxNR2U/k5BPynipLrlRjoP60AFiQtzzWvkYBrGtf8Aj5UVsDlaAMzVeZEXuVNZNmRmXHTaa1tUwb6Fc9qi0y1glt7ozzmIJESoI+8w5xSbSLppylYZbRtNNHCgJZmGAKS9jaHUpIpVIdcLj0qzppliv45YMExjfzVWaaW81mSec5Z5CcD0qYu7NpUuWHMwviFtI17mq9wmbUR4/hzU99nz40PSmXJCzRDPXAqzmK2kHF2D6MBXR6HLs1Sa1Y4B+ZR61gWaAPKx+8pzWi8/l3dveodp4B96SYHTTKVlzjoatWx3kZ/GqwZZYxJnO4A0+CXynxnrVaCsZ/iKEpYCZFyY2yKdp0vm2ojznIBBrSuIFubdoXYEOpH51zmnSPAgRuDG5B+lIZvW0m5jE3Y8ZpskL2srTwncoPzJ6UyX5JI3T+IZq5BJ5yKrD/eqgKF1Is4uEUZJXOPwqfw/q32SWJmBYwuW9yKS4tUjuRdKNpYbWFc8l6bTVmV0OzOC3pmiwHsum+ItJ1JBtuFjlP8ABIcfzrfgiZ2VVGckY968Oco5LZbBGUI4ro/CXjPUdGulW4Et9Z7gDGx/eLz2NX7QD7U+CvgJb65TUbiDOX3LkVs/tb+M08N/DSx8A6ZcGO51Lm42nBEK8YP16V6L8CdV8N6z8NrbV9EvYbhSirIinDxnuGz0r4u+Pnie98X/ABz1jVZA7WUUn2W0fqu1Bg49M9ahyuO551bRAMuMEAYAHapLtcCPtkin2i44xyOop94nMGem7FO4iKSMrGGA5LqP1rrtBtPNuJiAThNo/KsEQFo14/5aLivSvB+lD7FPORkLbyzsfTahI/lTAcYg3g21Qf8A6+a07OLy9DZhx8oUGqwXHhqzyOSTx+NdFp2nm81DQtIjUlrqeMkexYCnHUD2/wAZW5s/gBoelYALzWq492YH+VeSfBgpY/tBnHTZOmfoc17V8T41Sw8N6UpyPt0Zx7IgOf0rwf4aztB8Y7y6PAS2nlBPuTitLiueo+JfCn2pZdRgGTLIzNge9cgnh3TIraUXsKbyD94V6EfFdhb6HHFcyANtYkA968Y8XeJjf64YLKQhGOMg0hHk3jyxtYNbk+yoApbjFcc0LA9DXtviXwnAPDP26VwZCM5NeRXCbJXjz0OBSloBlOjZxiojCM81fkQZqJogOc1kBRkjweBUewdM1clQkYHFRwJDHcIbgF03DcB3HeqjqBUMQPQ00wDrVmQKZXMK7E3cK3JxTRycVXKgKuwZpxwq/XpmtLT7JL64MQbBB61HqNmLW4Ee4Nz2qGrgLpGo/wBmXzXJsobnfGY9soztyMZFNt28ttuRzwMfXNQKMdacpw4I9aLgb1vdvGo4yRVvUZW1D4e61ppA+TZdpj/ZbJ/TNYcbtitKwmSK9RJ2AhnRreTP91hjP60N3HY8o1BFktec49fSptE8V65pml3Ojw3Qmsp1y1nMoZd543L6EVa1ixe0vbq0ZCGjYjH6j9K5dXKampyRz2qdRn0N+z/4p0zQtB8UazqTCJrYK7qoywjHOQK+gtO8VaJ4j8Px6not+l1FIpOM/MvHp1r4Fle+tZpXsLp4Umj8qbacB19x3rMsNa1nSWb+zNSubchv+WMhXJouO59n+Ir7F4wD89cA81zMs5kOckj614LpvxT8V2jImoXS6hGCMqwG7H1HWvadOvDf6XbXpi8kzJu2GtosLlwE5+tIpzgqMntkUxpY1kWNpFDtyq55NUdcv107w/d3YfDrGQoJ5yRx+tFwuctq2pTXs1wscmWeTyIFP3UReS1dGt7bal4Zi0vXrb7daoNsc3/La3PqG649jxXnIvmsIY2UB5c4G7165qh/a2vWOqrqJnEkW4FogflZe4P1rO4jqtY8KzaZ/pNqyXNm4yssXJT2cHofeqFtBsIbPQ/lV/T9c1CQTf2M66jDMvzW0pCyKT1HPBHpVAfalZlvLd7aXcd0TdVNFgPSfhkPDsfxB0o+IZVj01J1abeMgAdz7V0Hx/8AHGi+OPiQtxoMWzTbCAWsDgABwM9AO3I615DDcMq8lT2GRSPK7k+np0FFiRDFubNPWBaRCdvPWp4vfrRYBBbqWAxV60s2llEQU5NaGhQQ3F3iXHHrXpHhbwhHqWrqEKY4pDsc7YeEJprASNExAGc461zOtaQtlKw2lee9fYlh4Ggt9DQeWvC8188fFjTksNTdEQDk9KAseSMgzgU9LVX5xxSkHcakRwi89KdhG7oHhl9RkKxPgnpXomkeB7nS7iOeU7wcGuE8N66+mXy/LgAjII5r6E8Ialba3bIZU4wByKaVx2LukadZNpqpdQqOOppmveBrG60KW4tI0J2k8D2pvjeVrKwjGnNtx1xSaB4hvo/DxWdC4xzmjlGfMvirTZNP1iWF1IAbiuf216H8Rp2vNYlkWELluwrgNp6H6VJJFgUU8rjrShehxQO4wKc10ehWTTRH5ucVhhMke9db4YdYY3DAH5f60Pa4j2zVGtbeVTFgfQ16J4E8U21tbBJWXgd68XubqS4l3nFWdPv5YZQodgfath3PobX/ABRbzWX7vHA6ivEvHmqf2lol5ZbvvROMfVTXfaAPt+kEyEuSO4rjfE+hMl+xKgB+KyuM+fvhUmzWdRjZSWhgcD9a5SwtRJ4v1ZNn3tyDPvXpHgfTZLTxx4hgZMFYmwPrmuZs9LYSajqQ4Zrkxfj/APqpgcz4SgSLUr2KVd/lZ81R0KHhvyGTXN6tYNpOvXFi3zCM7o29VPIP9K61CfD3xAgvpU3W07kSKejK3B/IU/x1pDLL5aDdNZoNrj/ltbtyvPfBpWA8yuYALsuOrg5FU0JinBB6HmtedcorY5DYNZdwuy6I6DrUMCzfR/aNOYjmqFq5lsmtn+8M4HtVy3uPNheFxgDpWW++1vg69DQBWIxKUHrirlyctt7BRz71GylrpHGPnNOmIMz+mKAC2B+1L+Fay/drKt+LhT2rVTkUAZOqkjU4s9l5otoi+kTNjJBJ57VHqrZ1YeirzWlaw/8AEglIHUc/jWVVqKud+Bo88myzoOnmS1u5sE+UgU+x61iRJnUl/wB413vh2IJ4MvpwR+8Y/liuHtzm+kOPukms6FXU7M0oezow5epBcAyangcgVTvXP2kf7Iq/GN9079vWsmfdJfsvYnFdJ4ho7ViYMvSRM/Wnxt52nzQH70fzD6UJIZbYLt5iIx7ioYZRbXofOVzg++akdjpdJuDNYhDztGKtSHAJ9BWLpbm11ryyf3Uw3Ct6dfLII5DEA/jTsIsRFWiVt3OKwr+3Fr4gfHCXC5Hsa1bJ86eozzCxB981X16FpdLFxGuXiO4Eeg5pgSQZnsFJ6x8Gmxu0c+Ae9RaTLmbYx+V1z+NWp4sSHAqgLcmJbBiCCRXOXyql2Q6gq4ratmCyCJvutxms3U4xJFlcZRsGiWgEMMjRKEPMXY+lWI50yG+7k4I6cVFEu2FQRzUcpSP5xy3YHpmosB6B4L+Lfi34bS3N/wCG79lWeF4JoWPyOCCMhfXnr1rC0rxVqMJlW4ZruC5ZneOdifmY5JXv3rnynn2wSfCg91q7DJGjoqwpKijBDcbvxpgeg6TdWl7ZgWsxMucvbTfeUeoPpV65i3Pb8cGSsnQ/Dx1l92h3TQ38WHWzuvlLY5+Ru4+prrr3TLi1utMS6ga2uHzvhfnaR1xj1q7APtrNWit9wI3SGvVNEsTYfC/xDrDZBFn9lQEd2yrfzrhYrfbfWsWcBVZz7cV6r4rgGk/s/wBnbZKzX9xECPXkE/zFMDk4reSTT7CzCku7KmPrXpvw301dQ+OicBoNNj49AQOP1rmPCdqr6qt7MAYtNtWuTnoSFyufxFer/AfRVh0LUfE85LS3852sR0QcfyOfwq4oDQ+JdyG8W6ZBnAtbS4uGPXBIKqa8i8LWA03xRql3MeY7HH0JY/4GvTNTca38VNXMnEUSpaHJ4AQB2/PI/OuV1LTTHZGW2z52quyJjr5a/wD1yaqxJ4X4j8Uam91cxpI3liRsEZHFc3Z6xd/2msrSFsEHk1614q8BNpull5IW3sCemeteTTaNeQXpfyWCg+lQ3ZgdzfXuo6t4c++wjAzj1rzG6haK6cSN/FXa2/iQWukGzdCCAQQa467nNzevJt4JpvUCKGFZDhsAdjTJrZRJ/ex6U7cV4HIpnm4boRWQFeWHrxVKWMr1FapdWqCaJSPemtAMo8daYcEYzVyWEA8io/LXHFVzAMgeWAhoSc+opzxzyOZHYsT610Xhvw4+r3qxIeD2ru5/hJepZLNFFkkdqm4Hj4hbPLU9Y/mH1rotY8MX+m3LJLAwC98VhtEyvjB460h2FGBUh+6Ru5PAOM4J9qiII6g/lWp4YhivfG2lWswykt3Ghbt98Z5p2GSeI/h5qusyXd9YCMz6dpkc+pBjjDHkY9TivCrhHjvBzgq5BJ74619h2mpKvg/4vX0KFJFlEXXOFEZAAr46vHaS+eQsDli3PuaJOwGjdyhdPLccjisa2jEtyUY4zzxV2/kIsI17+lVtOHmX6nOMVAGnpdpDaa9aXF8BJAjhm8sc8HPPrXt1n4z8NTwjZf8AkYQDY6EbcfhXiwYm6ILdBxip1Cg5Khj/ALQpp2A1PEviiXVPGZvbW+eAQkLDsJ2qB/jV/UvGN/rGl21pe26EId7uhwW9jXLzALEWKKNxwMCpFb5FUntS5mBqrexT36RO/kx53FmBOPyqa5m00WrqLyWY4P3UI/nWMQSQwGD0zTWJeQRDoPvEU7gTWK3AnWW2eRZGb926NtNdu4nuHEt1M0sxxukzktx3zWVoenkxtcyDrjavpW9sAIq9QIlhA5zTxHntVuKJWXmn+UoHGDU3ZJXWH/ZNSIg4Ir0Xw58NpNZ8NyanvChBkjd7Vw95bLZ3sto//LNiuarUBkMzwkNGcc9RXoHgfxfNpurKZT8vHJrh7DT2vLoQRfNu7V0Oo+Fr/RbBbxoyFxn6VJR9PaR8UNOfTVSd0yQBy2K8O+LuqWWqX7TW0iEk9F5rzoateKAFfoe9V57u4uGJllLZ7UCuUvK+fpxVrTHisNZt7y4tRcxQypI8LdJACCV/HGK7TwJ4LfxHfhTwuRmvYtQ+B0C6KJI0G4jqBTuI8kltLfxn44udZ0/SYtMtJdgWBOgx3r3jwzpGlab4a8xGUSKuSc+gqLwd8ORa6ZLGsfzKCM4rH1vRNd064liRmEecYqk7Duc/4l8W2kGpPbSZYZwMmt3w94k0ma0WF9oyK4a+8EXl9M1wz5ZjWvpHw21WJFuUkPHOKfMFyz4r8FR6xbPe2SI+cnpz+leI6t4dvLHUXilhIGeOK+xvCtjbWnh8x3q/Ngg571z9z4CtvEutsYbeMKCetRYR8u6d4W1HUzst7Zj2B21c1DwNq2m2vmy2vA+8cdK+zPCXwxstLlCy2yZyMGrXxG8E2lx4cZbeJAcdgOeKLAfBkdk7S4weuOlbdpYSxJlQ4yOwr2jSPg7Peag7MoAznGK7ez+DPl24DQKaLaWA8jqzZGMXiGRcDIzVbIzTo0lkk2xqW+lW3YD3PwdqWmQaaqEoTVbxPbR3Nx56Mqp1ryG31C80+XG91PXGa0bjxRfXFp5O8jjFRYdzCWyTTvifqRTBWezY5HcgGuc0bS/tXw11mcLukiulm4/HP6V01vIJNeF3I2S0LoT+FaHwl0KfX4b7RrdgBcMQ276Ef1phc8c1LRjrGm3FtGN9zGPMiIHJAGcVzOpeInvdC0+ymh23dixiEvTzI/Q16ZrGnXfhnxrNbS7kltpjvH95Qa5X4peDjpF3Y+IbBQ+l6ovmJtH+rkPBU0DPONVsxFuni+ZJCCMevpXPatCFuUkXgOtd41osk0mnzcLKgeMjsa5XV7R/7P8AKcYe3Yg1FmBzysVcY6ZplxHvbNShcL65pH6UWYFWA5uEQ9ulRMCbhhnvVu3iP2rdjgKaqsCLps+tICxCvzr9a0oxjGaz4sgg1oxEEZ9KAMLUCH1Z8HPauws7Jf8AhB5JyME7VB981xsvzX0jf7Y/nXoMg+z+BLZRwGYFq5cRG6Vj6DJVDllKXQzrHXbWDw3Np7b1c5wQODXLw4EU0meoxn8afOcK7Htnmmqu3TR6sa0hS5HdHn43GutaL6CKPKs2bueayYwXmZz2Oa07t9lmB04qjBF+7JJ61rc4LE8EuboKSArfL+dQTfJM6np2qYxKqghsGluFEoV16gYNIZZtpWuLQbf9ZEQyn1Arp7Z1u9MRwcttOfY1xkMzRvhDtI71v6LqMQuvLLBFcjKn1qiS9pUgXUJ7V+jDIHrVtpAu+JxhTxg1n3f+iaxFdLkIxwSKs6mSka3i/dA5z6UAZFjK1vcvbE8xSZU+oJro2VZIBMDyRXMXq+XfQ3i8LIMNXSae3m2QzyMU7gQkYYEdqp3uItT8sj5JVyM1pTptO0cGs7VY3uLYSA4khIwPUU3qBVmuVjhJ4OO2etVbZnuZjPKhCDoKhngZo1kVxjPze1S+axjWOPGF5PvUl8updJ342EbQep6Vc0tIrrUVhaMyRKQWUHaPzrKigkvRukfy4s7fKB+9+Vdf4b0BbiZm1aG5tLCFthhhGGcjsc0LUJQaVz0fwfPJqfiFX06OMx22PtF/IuI7dR/Cncmul1S8/t3xZ9vZ9yoPlJ64Hcexqhp06XGkRWFtbpaaZbrtitYRtGT/ABMerH61ct4RBIsIAyEAyOMDNaEGv4esjqniq1hKkiWVVI9ACM/pXafFXUln1Hwj4dhGIwn2x1HbJIH/AKDWb8OrIzXF5fBirIi20Zx/HIdufqM5rP1S8bXPjzq0sHzQWKi2gz68Lx+JNOKuB29vYTW3wxuHhJFzrt7Hp8WBztQgnH1r6F0Oyg8N+BLXTwoT7PbjeBx82MmuF8N6HHf+NNH09o/9E8PWiuwIwGuHOcn3Fb/xG1U2+gvYWz/v7grbhu+ZOOPoDmrWgHmzawsemanc7gk92TuJ4IMrDP5KtbXhGeHxF8QrecAGx0q2EUY7Fz1rwPX/ABFcNq1ykcreX52FGeOBtFeh/DzxPb6RoexnG4/M2DyTVCse4+JrHTNVREfAx94ba8Z8c2eg6VAQIVzzyBWle+PozMwRiWxkDPWvN/HeqXep2pk2OowSayluI5E6AmuX8slsh25yMVzOs6NLpd0UfI+tdP4a8Vw6MWEqk5NY3inW01i9MqDA9qOYDnuKic/N1qTNRsrE5A4zU2AiZwrDnvVuG0SWzMxcbvSqckDF+hoDvHFtGTzxS1AI7WSa7MSndV+58O3NtbLcEcHnpVWwuja3om27uRXoCW+pa/owWC3baF7CqA5bwnq76VqSN1Ibpj3r60+Gt7F4g01EuEHTuM1816F8N9avr8sLd12HPSvXfAXiB/Cusrpt/hf4c0rAeleO/AGhy6K8nkKJCDzjvivAbn4PPezzSwSbeTgV9P6jqel6voiusu7K54PeuFuNShhle104CQ/xynovtmnYo+erz4Qa3babLdlow7OUhgY4LY6n2HuazdG+Fmoa1cTT6RfedLZkeXeIdsCSKdwCd2ORiu3+N3jRvDvw3vZbC7WW9uJPsayK+WjGOSPTrXC/8L+0nQPhnpnh/wAGWk0l3Hb7JbmZdvlufvNjufQ1d0BkeFtda6k+JeizMUuLiwM7xE/8tEBV8Cvnmdd07kcgkgfga6qz8T3OleM5dWkGZbyKSO5f+8HBzn8a507JZZG7klgPTmsZMCjdS72VQOAKn0cBrsmq8q/vjV3R48SyH2qbgWZHMeoLu4BNXhgj2rP1HKvC2MYPJq27lLQSDrjj3pgRPL5s/lj7q85qRGzKQemKZCgjhMjfePJqOGTakk3U54FKwFuRiMKCAfrWnpGm/brgKpIjByzY6+1VdG0mfVL7Y2FQYaTPUCvQ7LT4bO1WCFAABy3rVRVwGQW4ijVAPlUYAqysRJzipVjPrVmNMdTW4rlcRjFAi5HBFXcL6UHZjvSsFjd0jxnq+maVJYW8reW4wR7VSh0i+1i7ecICXbJLCqcfljBxXXWfiCG00xYoQA4HPFPQRn2Fu3hvXY5blVYZBI/Gu48V+NdM1Pwt9liiTdtxx9K811fUZdSuDI5b0BrOH3COc461jqO5BN81wzLwCakhtnkIwCTTo1w3IrpvD8UMl0FZQadhHffCy8l0q5WRoSVGOcV7Tr/xOs7LQDGygOF6fhXL+AtK0541WWJeR6Vh/F7SbO0tzLbsBgZAHfFIDT8LfFxZtRkgQEBjxXeapcrfaE15sDOwzXyJoWpvpmsrNtH3sn86+pvAXizS9Y0lYp3QhVGciqAo+D7Nb/WmS8wqBuh+tej61PpGi6KCjpkKSRx6V5D498Z2Xh2+LaZKobP8OK8p1n4qapqTGN5mKYxjNK4HtlprDa3qLWlu+xMkZz612Fi03haITtiQsMmvlnQPHt3ZagjRElmYcfjX0FourXGraPBdakcREDg0wO5tfiFamTdOgXHqacPGNhrc32VZUIzgDNeYePG0i20A3FlcqJNp4U98V4r4c8V6tH4oWK2lYgv8pz70AfWV7r+neHAJWKHdXQaL420y/s94K9PSvEDpOp61aRTX1xhSATk133hHwzBHYMqSgnHJzQB88LHlgMd67Dw5Z28LCd0VyOcHvXMBVQYNbGm6kbZxlcqPenIdh3iK1kudQLxW4VT6CsyDR5pFLLEOK9D0We01edUZAOgwa7+38EWUtqHWMLxnipuI+e/7JuElyqZIGOBWr8Mri48O6tHLASGWRsn+8OpH5V7WvgO1jkZ3AwfavG9dibQtTke3H+pnZsDuKYFP40R2Os+IxrmmxBGli/eD3A5ryfxPqzz/AA3g0KcsyRXXnRHH3c9vpXp97KlzceaPmt7gA4P8JrzXx9pn2HS4rhD8rSY4HSgdzg/E1o9naWl9FktgcgVmalbW+pWQuYwEldNjjPfHWvUrLwmnivw1fRPqllZLZwecEuH2vIQucKO5OK8mt0eI3Nk+GZGYB/5UrjOFkiaGR4WUlkYimFPl5FbGr22W+1L/ABHDgdiKr6ZpFxqt1JDbPErpG0peRtvAGT1qroClb7NzEHI29qzZgftnHTNasC7IpgQuVGw47nPWs+UDzsmsgJE4UZrSRCLcnviqCqWVV7mtG4cR2Tk8YXrQBzDgtdsATy1a0l7ePYpbtOzRKOFqhAgMm9vU1bG0qwz0FS4pm1KrKmmovcgumJRU9anZRsji7YyaqqTJeheuOasbwu6QngcVRi9Xcp3jb5BCTwKgaTYuxcEUkh8yZmIwe1RlAT70rDuDO5HU0sMnJDtj60+C0urq4WC2jaWVvuooyTXZaT8IvGmrRLOlgIFPI8w4/rRYZxMpC8gjmlhlKSJJg5Ug5r0i6+CPjaO2LCOB9oJ2rJkn2ritU8Ma3okpTVNOmiUHG7acUCsb3mrqGkMBjcFyuOSeKfaTi80zypANyDaVNcna6pcWU0cqEAIeV9q2LG4J1AzQY8uTHmAnoTTCxGI2Uy2F0SYmb5ZD/CT0rX0Nn8p7V8h4zgD1HrUGpReZZyMvJHPFQ6HqEs04AGZIht46svegLHQXA3Wm4DLA8Yqqw862SbaD2YVeciMCRD8p5HeskS/YtSa2Y/uJfnUn1qhGRdRGC7ML8xS5I9qpxg2zmZs88IK29XtwIt3UAgg1T1CaK6tbeO2iCtGMP9feoudMIKUdypYS3Caxbz2oJmEiuoblcg55HpXu0U93e2j398YzcTnznEQwvOAAB7da5j4beAFvNAuPFF+W8pXVI1xgYJ612Wi2pktVhwcITuz2ANUk0c8pPY3tPhFvpiRvjcTuatGS0nh0QahcxbVunKJx/d64rZ8EeHzrnie1NzGRaRv5gU9G2/8A6q3Nc0x9W8WaD4UtV2Zdnk9EUvgn8geasRr6IkHhPwJZX9zhpVt5dVnX1PMcI/EjP4VzvwX0lb7WBrV+PNDSNeyg9W25wv4tjik+JmrGSweyshtGozLFEgOCltCAEHtlsmu3+BWki81eSNUP2KwVN744kdfu/rzTWgrnt2kW6aB4Ymv7whridjdzyEcliMAfl2ryPxp4lDXVxdynK6day3WP+mh4QV23xA8UQxSf2XCxKQgTTsOAxPCj8K+d/Gepzy6Fc28e4yX0o3HuEXkj86q4XPN5755ZPMYkkszH6k0Ra5dQnZHMyj61SuAy/IwxiqTNhuafMFz0bwjqsF3rEYvZsruAyT717D4kXwzJ4SGwxmQJyc+1fLlvdywzAxNtOQciuw0YazrlzFayTP5bcHmsm7hY5vXIoE1aQwkbQx6GtjRPB93q9k1zHIFRRk16nF8Drm58qY4IcBjkVa13wZqPhbQGS2O1SOdo68UxHgmoWZsr94A2dpwWrR0EWJ1BYrtQyNjJPaob9XN9MZvmYsaqqpiXCk7ietAHpmteGdA/sMXFiytI65Cg+1eeQeFL66vzCts3U4613/w5ubKfVY4dVmBiDAYb617PdHwlaPEbVYd5A6UrgfO1r8N7/wC2xK0eMkHrX078NfBFjZ+G1juIEMhXBJrita16xsdZhZSgUkdq9Z8MX1tcaFHdJMAu3JANMC1/ZFnpMMj21qpYg18weOLy4h8cSXLxOAH4Cjrz2r6M1fxxpVkkltI6hsEAk14l461S1tvBevfERoF8vT08uzDj5ZJ3BA+uDg0AcJ4o+M9r4XCaPCZ7m/KgzqjYSIY+7n+8a868R/G7xVrVj9g09l0uzIwyQ/ef3J9a8t86a8uJbud3eWaQs7OclsnPP9KlXg1HMO5HrN7e3mmstxd3Eql/OYSOT81U9NYm1O2rk0e+F1POQeKztLfAljPVXxii4yvqjZuwBzgVSSZo+Bx61Z1Bs3xxzVmz09SnmOM55waT1AzHO5tw5rR0oFZJAeoGann06NkJQ7cDOBWXBLLDLndznBqQNi9i3QIfcGoWmDyKu75VFPMUkkIlWTcT0FQxW0dzM0TqY5lGRg9aoBDdBoWHvjFavh/TBc6tEtxkxu4XYPc1Qj0oxy5L5BrsvBdj9t8ZabaqM5nGQPYigD0nxZ4dbRNT0qWO2jiSaDyGeJMCQKu4E+9Z0cWRjHavVvibaK3gi2lAw1pNGc+zYBrzVYwQCODit4oCusIHapVQVYWMVKsfH3aqwrFPYCcUoi5q0Izu+7T1hLNgCiwXKewdAKdjAAwauG0kT5mHFM2Y/gpcoicrbDTeVG/FZjAZOBxVsxnPTj0zQY+Pu0cqHYphQBmug8NOiXys5wuRWR5eOopyl4+Y221nqFj2dPGMGjWiG3bnb61wfjHxnea62ySQsvYVzL3M0kYR3zVcwyNzzSsFiFjj5u/etfSvFN9pKFbZyARWW1tJ12N+VV3QqeQcfSi4rMu6xrN3qj+bPIGPvmsfdz0HNTEEtg9Kb5eeKQF7QGSDW7eWdv3YcZ596+idW+Ivh1fAsen2DBZggXIPXivmuOBw3yBs9sc1dhtLqQAork/SqHY9UjspvEOkSym5O3kgZrz23uv+Ee8TbyN3ltj9a1bTUNa0rTfJRXVSOSa4/UJpbi+eaQ7mbJ/GgR6//wALZkNmsEa4AUAc13/gP4hzWtlJJOc7xwDzXy7aMRMN+OvSvd/Av9jSaIpuGXdj1oAzzyfanKoPTIptPWnIo1NG1NtPuQwJHIr2PQPH0P2ERuy5AFeCuxUmpIb+WEjY2BU2FY+mofENtqCfK4B+teO/EawUalcNDg7yGGO9YemeKLi2PL8DnrV2TVX1yYRyDOePwphY4m2cwzGFsmEnj61znxGd28PW68AeccZ717dqnw/UaalzZ5JK54FeN/E/TprPQ7aOYEEXHBoEcBeyOt4uCQyoo46GuW1W1a212W4iztVRJj+8O9dZPazXd4EgBdzFuIA6ADrWfqluEe0uZeVeMKw9RnmpHc4TUYmjllA5jlG4CsCYSIpZVZSvBKN2Nd1qumtEHsZFIdcSRv6qfT2rmbRo4tWaO4UNGx8twR0zxSsxmPbqRZTOTkjpVFhmQH3rob6zW1S5iQ/IW4FYOP3h9qQE9ohaUt1AH5VNqTAWDjPUcVLaRBLfd3NVNVP7tIl6k9KAKEQCxDuTSyt5cefUU7G1QPaqd1Ln5RzQUSWZZ2d8c9KbfSbYxGDjnmpghSNEjB3sMkU8aUZhvlkIJ7UEmbH+dN8t5JkjiUszEAAdzWjJprQnCuM+hr0L4QeBbnW/FcGrahbEWFmdyhhgOwORVWHY9F+Fvw2tdC0lNX1KFZtSuAHG4f6sdq9WjgXaAU4xj5TipYrcqqqi7VAAx6Cr0cC4HFVYZQW3A6DHpzVS/wBHsdSgNve2kUqMMHcM9frW/wDZwe1NMABziiwHzf8AEX4HbIpdY8L7t4yz2oHXHPFeJwCbTtSa2uopFGdkiOMFTX3u0Sj5d5UHv2FeX/GD4J23irwrceMfCVtt1qzBN9axkYlQDJYD1xUtWA+f4fNgQCaFmRhkcZyPSsW2d9N8RrPAMMrZweMrnkVds9TvJbaGyuSw+ysUGRzkdc/Sn3229ceYqqwGAy8E/WpFc627thb2EV9CN1nMu4f7B71zWqQNLbshOWX542FdX4RuBe6HNo10QwUYUHuK5C9iuIZZLAtueJjLE3qPSncRWtL8PALO7+ZTxuPY9qXSrRE8TC1viVt3dfNPqCeD+FVdsU8U85O2QDGKuafci9Q2dwQJVG0N/eU9aSQte59O6hcaPoXw1j0qylGHtwsCL1ZiPvY68Zp3hbSP+JLcXl0QXZc7PTisvwJ4T08+GDqi3r6nLLAVjklbPlYH3R6fjXT+HPls7q3brgnNajep6L4HhW31GPaFVUhLY9OK5ifVZNP1vxH4jBbKxmxt2/iBYFSR7DGfxrofBwkuJykb4VYmMjDsuKx9D0e18QC+sJ3aOFUlmZj2dvlB/DAP41XKB5jLeXeteIo5v3kkxxFAg5xz6e5r618K2dt8Mfg5AbhVF9L++lU/eaVh933x+VeH+BPBZ0zVhr2qsUjgcmIkctg8EDrXZeKdW1XWbuK7uGYQW6gwRn1HXNLlJMXxLrUk1yVuHHmTZmk+bOM/w/hWp4M8IWGveG7rUtSlVpZAVhU/wqvOfxry2/vZLjV3iY8FsyPz+Qr174eQ/wBoWoKlo1RcAdBU2A8I8e6Mmj+I5YYjlN3GK4ubh69b+LWlTQ6/IyZxnrXlLxkE71zjjNSBVQgSA+9dz4d8SCze3UR4Idcn8a48W+4cKant4ZFYBM5z2oHc+3vCOvRXvg6O4baXCjHNcZ4y8YR3kU1i0W8rkdK8W8P+N9X0mwFqJH2YxW9oeuwahfO16QS3c1QWPPNegP26STYV+YnFYkmRggc13njKOyNwWhbqeMGuJkUAkGlcLEcNxJbziWOVlb2q8viPUFuFka4ZgvTms1lqsy4U896QjZ1TxJe3qoTI25e+a9F8EfE6az0xbC5mfAGMmvHXJxjvVvSbOW81OOKBiGZgPpzVAd/4o1+61HVmlglkYMeMdKu/HS+Nl+xb4ZsIVOy+1EtKT/ERyteo+BfhFbajocc16wLFRnArm/2ufDkGi/s1aLaW64jtL9FA+opXA+JbMjy8e1T96pWTfOwPpV3rUALkVlQER61PFjAIyK1ORz6VQuo9k8NyOGJw1K47mdOu7UsH1rajwkSr7VlXKFdWTjg4rUPb3xTGPBG4Z9axNSg8m4LrwGNbQHIqvqcIlhXA6c5qQK2mThsROeOlXpos/OozKvQj0rCG+2lBGetb1lcm4gC4G8VQE8DpLaq4OTnBr1r4F+HzeeK5dWkUGOzTA4/iNeOhjZ35x/qpuSPRq9c+CniRtI8XtpMr4gvBt5P8VCA938WWY1HwTqdrjJ8hpF+qgkV43afPaRSe2Pr2r3p0WaB4WxiRSv14rw6xi2QCIniF3Q/99V0LQAC8jiplTParAiU9KlSEelUBWEJPFWbOErJnYTg+lW7az3zBO+cV634O+DGu+I7NLo2qwwPyHl+XIo5+5J5DdAuoAjxniqTW+DyK9S8deErLwxqB06PUIrmZFO8w8hT6c159NGM4FAGb5Q9KaYlx0q95GBnNMaPigooNBxkVH5RzjFXsAHp+lb+geGbnWpAsCbs9gKkDlo4Cx4Ukj2rUsrCSaZYjGdzEDpXtXhv4SFcPcwDBHOauar8N3sL5JrKAEAjpWYHD6f8ADm6vbEOIASRkYrn/ABB8NNS0+F7hoiEHWvpzwXbXUSJBcW4AUAciul8a6DZXHheQLEm5kPb2pWHc/Pq6t2gkMbcENiogq7wD6813vi/wle2utzMI8ISe3ArO1Lw9pCaLZSaVcXEl24P2uKVcLGR02nvSIO9+Hnw3stf0JrlpU8zGcE1v6B8PbK015kuwpiRuCTxXD+Bdc1HSLxLQTssZIFe/adpsOr6YskEpMrLk4qiilrngjQbnw1I0Ece8L2HtXzF4g0iHT9XlixjDnFfYL+G7y20KZVkJJU8Y9q+ftc8FXuqeIZVIbO49utBJ5S1kCN6rW34f0/WbtHWzZ1VR0FdLf+A9RsI1P2diBzxXefDPSo47edbiI7tvce9AHMbT/k05Rgc1qalpktnIRIuMeoxWXkUPUojkFMC55AqY4LDuKnxCFXA5zSuBLY6Nc3jZSPg9xXa6d4Zaz077S/BXk5FbHw+htbtdkqrwK1PHk6adp5SAlQwx0pgdPot5p58Mw+eyM23GCQa8L/aM0uG28OWN3DGB5lweBW1Y648dvDP5hCK2GFc58ctft9b8Fadbwk5S4JP5UEnN/Anw7Hrfja+mvIg8EFo0eCMjLDArifHegXHh3Wbrw/cwfPbXDPA7Dh425Fe1/s4tBZy3VvOFV7+IMhPU7am/aG0SzutMiuxGguYnCrKOoU9RSsB4YmiHxj8MX1HToR/a+gKfNjUZNxbHpgeqnmvF9Zt/LvmdBgvk49CP5V7J4V13VPBPi0alaquRlJIzysqMMYYVzPxV0iC28VXVxYwCO3u40u0C9F3HnH40XKPN58yWxaQ8uSf0rBihLTFT1LdPauilXFuiAZI61k2yf6YcjpmoAtqm1AvYCse/LNqCr/dHPtW0zqiF2PA5rnw5Ly3T85JFA7DJHAVsdQKoh1QmVzz2FXXia5PlRg4IzurFuVf7Q0bkgrxQFzt9F0DUr+2SeC1XEnR3PFdVZ+AJZ1Bvbwqf7kP+Na/gZJJvBNhuJOcgcV6PpGkrIA7LV8ojl/DPw00gTrJJZGQjB3zNnNet6RpcNharb28CwxL/AAqBim2NqI0AVQMCteADGKLFEqRrgVaiiXFRxqKvQoNtMBqwg9qGgHpVtIxtpWj4zigSdzKlhXOOn0q1oWovo+ux3HymN8JKCOGUnnI78UTR5qnIpU4Ayal6jPFP2ofgtB4T1aH4k+FYV/sXVmH2mNeBbSHr+f5V8/eWssIlVj93Oa/Szw7pWm/En4Wat8PNcxLFdQmNCwyVfB2sPoTX50eJPDuoeEfG2qeE9SRkuLC5aF8jquflP5UrCsZWnX9/YzpfpvCxnLADrit/xIkdzbWuu2RHlSncQD/q2/iU1hSXjRsI05QHketW9MmjiSTSZmJs7hTtJ/gfsfzpCMi6hKXbFTtD4YCq7wyQuhyylhuDjjir15DKAY5G2vGcf4Vq3titx8NbbUwu5rS7MEjKP4SOM0Ab/wAP/HOr+Htdsw0/mWEzrHPbg/KckDP1r3/SLiKPWXjRgyO7Ef7pGcV8jwzj7P5aQtu7EdjX0N4X8Q2epWmmTW9wjXQgCzRqclWX1/CrTA97+GzKYtWiC/vFTaAaoeArOSe51WHeQi3B3e656VV8D6iIPEF0iuNssYJOa6TQYYtL1JJD8qS3Mkb++RxWoHavottFPbruMwH3Qw+VVrF8T6HealE8UDCCBiA7Be3oK29D86+v5PMkbar7AvpXWaglrHZYYbgB0oJPFIvh3HeusNohVh94kZLe9emeF/C8fhzTwtyOowxPFWvD+pWqag4EWDnjiqXxH1mWPSXe0D8qeV47UuUDmfiZoOh32iy3SSLv5xzXzhP4cnlvnjtVLAnjiuzspNf1/W/srTTNCWO5SeK9WsvCmn6fYxfu1ebAPHrUNWA8X0D4Zavfsf3QJPbaa6K0+GjWl4Ib1SrMQANtfQvh/TfsO2T7JgEdan8QaGl8BcQQbGXq1KwHk+o/Cu0j8LLLGqiTaTkD2rxG+s7nSNTkjR2JViK+ldb8WxaToz2M53MqkDP0rx3Tra017xPK9wcKzEgUyjz6Zrq5IMik89aozQyBsEV7zB4H0+e88uOMEY61znifwK1ncYijPNKwHkRi+bGOa63QPAUevWPmw3aiXrsqTUPDs1valhCRxydvSn+C2vIPFMMcUrKpIUjPvRYkxde8B6no8LyurFFP3sVm+HLpNK1ZJZY95U9DX2a/g6y17wakM5Xe0ec468V5Fe/CzQrK/mF1IAxbApgdp8L/AB+NTu00+IbVAUYrC/bPdZP2d0Bddy6hFgZ9uax9F8M6l4Y1RtR0pCyfw9687/aW8R63qfwzht9Q+VWvVwp74pWA+VI2KTDHetKPJXJrK/i49Ku2s3G1jUDsWiMgiq90nm2pUDleRVnqM9qbgDJPSlYLGbGonSGQ/eQ4arpxtGOtUiDb6kQPuPVz19utMYm4hhmllG+Nh7UyTse1PR8YI+YUrAUJIRdWZGMMhqtbTSWdxtGever8P7nUHizw3zDPrU1xZpcKQSA+ODTASYrdWDgMAyjcDWjo99LaPaX0RIniZSCOMnPNc+bS6ibYj5Heti2hdLJEY5NCA+0dAvv7U8P2WoKMmWMN+Q5ry7ylj1zVYQPlju3A+hwR/Our+FM8k/w0svMbPl5Gax7y1K+JdT2ry1xu/Rf8DXQtQK6RDZnFTRx4HSri6bctb79jAetReW8fGc/UVQHZfC/TdH1L4k6fb63cRQWgfzHaU4U8jA/Gvqjx7480fwh4HdNNuYGnkj8q3ihcHaMYDYFfFMasJN2eB0BNX0uJpHQTSvLzgF2JIHt7Vm43JL2rX819cSzTyb3kcsWxyc1z8yAMTW6YoWXk81VmhiU5JHFXqBjlflFRsgzXVaPo66lKVC4OOKpa7pLadJghSPWmO5z7BQ3JH5V6z8Jbyzg1CNLjAIIPX3ryV+Hq7Y6nPp04mikZT6is27DPs251S0itIzbsMkdq0dJRdRwZI84I5Ir5x8F+Lbu/vFju7gmNcdTXsVv43sbCJYUmXJwDzUgdprk1vplpmCJA4HauOl8aQeaLe9C7ScfMa6vSHsfEFuHch8jpmvLPi7oA06ya7tMIVycj2qkrgdrP4S0HxNpwMMcTM4ySBXL33wf03TrN7lkj28ntXlvgf4s3mhagbe9mOxSAM5r0i9+M9hqlosDyjYeDUWJPM9d8JIlz/wAS+Nt4JxtFep/C20urFFGoI5TAGWrY8HTaDq06MPLYsM4PNerW+h6b9kCpEinHYUXHcqrc6VcQC3O3OMYrmpPB+mrqIuwgGWzyRXRHwrCl958T/h6VLq2nv9gVYmAZRnIouIoSeDNIu7IeZCpyMdM1xP8AwhcVhqswtI8KewGO9bMHjCTSL82d6flJ2gmux0uS31K2+1RMjBu55ouB4QPCo8Z3t2tvqFpZGDDfvmxmvK9QtfsWqTWjSLI8TlN6/db6V6N4r0SWxDTRySR4/uNjdXnMsYDsGycHjJ5pjuVcAc0wkg7gcn0qVoj1puFzilYLnVeF9cGmSBy+M1b8VeKU1WBYt27HHWuL5CnaOPrTRyRkAUwua+kMJLWaxfndkg1yPi21uZre2sz3nIwRW9ZzNa3yzKc/MMj2zW/qOjrqni3QLiIDyJjuOOmaAsUtIs7jw7p1pqFtw9hIHcL3Vuoq58UNRbUfDltc5yszLXpt34Uigslbb/o8yeVMpHTPGf1rwTxfe3Fqi+H5SWWylcKepOelAjzbUW/fM7c89PXFZfi2/GpaJaiRSGtbcwlj/EO1b/iTS5NLntklyTMnmc1ymvH/AIkrjGCzBfzpWHc4eSME4/Osu3i2+acEkk4+lbzICsvbZjn3pbK/0aPwhd2dzpTSam8uYbsPgRr3GO+amwzltTk8u0K5wWGKyl3BQuOvarmpuZLjZ6HpTbSFpb1URd7kYCjuaQ7lmJDFAqhQT1zXPataP/ai+Up3SHAAHc12h0PWZGAFg4GMckAfzrpPCvgB7jX4L7VFVjD92IHjNOzEd74H0V7Tw1Z20gziMNn0Jr0Kxg8tAoFUtOsxbwKigAYAx6VswKAufSrHYtwLjAq7CBkiqsJGQatw8MTQMtxgVeiA21SjIq7D92lcC1GDgVIwypGO1RoRinbvemKFralWRetUZkINaL9TVOYfNz0qdQTubfw/1X+yfGkEhyFcgHH1ryX9uf4fQ2OsaX8TNHtxGL4C1vyvQuPumu8tJvs2pwSg4IYZ/OvWfih4Ng+J/wCzNqWiFN1x9j8+2J5ImRSy/mQKBn5URqzDex5FWRF5sOzJXjcPrUTQXUNzLBMMPG2xlHHzBsf0q3bqwuYVYcHipJEkmS7tgzsBKPlJ9hXoPw70pPEXgDxTogAEoQXEQH94CvN7qCS3mKuoUZ5r034J3q23j77Ofu3duUK+rDtQB5vDHs8y3ClVRyGbocg11ngmx1RvFEN3p6xwWsUg86WdgibT1I55OKf8QtBbQ/iTqNtH8kE5F1F6HdnI/Q1y7PePpqWfmyiFG+Y7sZJ+lUB9X+Hb+BNft0hmilgZigkjPDAjr+dejQq17DPZhsSlxJGQfutXx94J8fPo1iukaszGMNvtbmMf6sj+Fu5zX1b4X1Yaho9h4kWPCTr5BA5+cDg1qncD1HwTceZeu7gb/KViD3OcVr+INRtbTT3luTtPOADXLeF4bzTfGBgu+TPF5yAdumV/DIqXxmkd7pjlztCk4ye9PQk4nUPGv2C88yzJxz3rtfDWq2/i/Q/KuyN3TmvnbxJfzWly8SL8q55pvhL4g3+knbCxwDyM9KVwPpxvC2naJYy3FvEhlOSpxVPw/plzPqrXlzMfLDcKTXB2HxI1PX7IWqRkvjA+tdxp9zq8PhlppoSMA5OKzbuOx7XYTaT9iVJChwoGc1leKNQ06x0eX7M2WZThRz2r5ovPiVq9vfSwo7Kobb3r1T4d6vbeIbZTqc6u3oWphY8V8XNqGoa5IfLkCljjIq/4K8LyzajG8rbCfXvXqvxC0jSrYxSWoAOecCl8IaXbSWiz5Xco71TVguSxaNDpGycvuyO9WksbDWrpfMiBC+1a91p4vkEAb7tJ/Y9zptvuhJLYz0qLhc8x+Iul2VnYsltAF4P8q8PtNS/snWvPC/MrV7X4+mvcP9pU45wa8M1C2a71A+SuWJ4FMR9M/CPxFP4riNvNJtVBjrXIfGRZtK8To1tOdueQDXPfDPXv+ENvGkunMYdfWub8deL5fEHjFpFctDng54oA9B8PfEC0h0iO0uYizYxnFeLftP61ZX3hHRLW0K7nunlcD2Fet+GPCVprejI8Z/fsPlweh7V88ftKx2Nj400/RtPYtFaQFWfqHbnJ/MEUDseGjhs0oYhs9KTtRWVxmhBNvQDNT5FZcUpRsCr0T5TNFwIryAy2p2j5wd2aW1kEsKs3UfKwxU2SfcVXhkOn6ukigHkMoPTNMCRxnOOgp1q1n9mmSd5Vnz+7UDg06aQy3DOyqGfk7eBVWVds4YUAPv02vHOowUI3EVOrCWEOp5xUluEmdIZOVk+Vj6Z4qARvp+pTWNwDui+4T3BoAnXOwDgU5mAUbj09KbnikOdyggnJ6DvTsB9S/C6MxfDm1jzgkZxUk0Sr4ivmYdJVJ/HpXR+EfDdxpPwf0LU5JIiLpOI1I3D61NoGhx678QJbST5VlWN/wxWsH3AjjvrVdPEBi5Ix0rJvdIm8o3KxkJnnivoCy+DdjJFFIHzjBp+v+DLa20Z7KGAM2MA4q0xXPmkxgdKULtGfSuj17wzfafeuTEQhPpWLHYyPOsZBGSAc9qpuwiFWk29+algtJL2dYh1JAFeoeEfh0mp2oeXOcZHeum034XG11cSeXlQQfu+9LmA4DT/Cmr6Ui3cUeQwrJ8VafdrZedcryfavraw0Cy/stIZoUwFAyRXlPxP0K2W1ZIIhgZ4ApXHY+YpIiZQqqS2cADqTVuwsEub3ypPlx1B7V3vhDTRovjG31S+05b6GFmPlOvX0pmp+DNZkvrnWRb+VFPIXCIMCMelZSuM4+WSTTLrFo5AHXFWtP1O/vtVjUyHGQOvvXf8AhbwCmtEibJYdc1Q8ReFI/DeqB4VPB7UCue1+AzNp2gRTs27IB5rj/ij4nF9YS22ASMioPDniu4OkLZqG4GBXLeLbO+MclzKpIY5IppjPGtVj/wBLeQZBJ7VWhuWQD983BrR1Vh5h471hyYJxnHNFkKx6H8PvGU+k+J4RJO3lZA5PvX1zpXjqxuNGhZJlLlQfvV8CW/mJcIYg28c8V2ui/EHUNKZI5SxCdjU2Cx90WniSLy1aYhQehqSbXbOVT+9zxnHFfLWjfEjUPEEsdtCGVRgEivR9Pa5igE087YI9c0hG34vs7S6LXKMobBPNV/A/jC2sEuLO4m+50596ltUs7/MdzN24zXC6zoS2WtO1pJ8rg8j607ATeKr++1GZ4EQkZxkCucj8LXk9s0rRkd+levaNBpeq7QEXewz0rYbS7exjZHi68ZPQUwPm+40yaK4MJU8VQls5Ec54r2e8sNJ/teR5NmSfzrlPEljpu8C2A3H0oA88MTg9KChAzg13lh4JutQg8xImIAzkYqtceDb6G4MflsO3NAHFZI5HXsK67QNS8jShCy75IDvjbuO9ZN/odzbThGQk59K1tD0i4luCxibG3BAoKN1fiQ93bvazKQqqQfwFeNandf2n4se5Ybl80yOT12it/wAR2LaTcXRO6Mk8A+hrL8PaNPq99MYiQ5TeR6CgVjH+JsttceJLWSzP7trdcf7NeZ62NxhgPOfmP4V2mv208esywSht0YCEN9a4/VBjVHXGRGtK4WOUkRRpk8nq2Kz5LJbfRWvpZQCc4StW6QJ4cjk/56u2fpXN6zctJbR2SEj2o0GYGTJM8xGeada3LWd3Hdx/ejbd9Mc1fSER23l7M+9UHhyxGMc81AHsNjc/bLCCcncZEB4Ndx4csVS28987j0zXl/gGdrzRxaMMyROB9BmvZ7GMRWUaA4GK1uBejGFGKuwnjHaqcfSrcP3aRRdhYAdeatxtxVCPjFW0PGKAL0bcVchc96zowBzmrUbj1qQNJG+WnZNVY36CpvxrRJMnlHEgn2qvLiRsJzjk9qmLDHBqs7Nk84/rQ7IaVirIQsgOehr6I+HN0LjweqSfMqjBFfOsvzZ9a96+FkmfDyKWwCuc+lZjPzz/AGjfAbeA/wBo3WtPtYFjsL5/t1sfRZMlh+YIryho2Fyil+BzxX3p+294GGq/D/R/HFrbfv8ATZfJn2jnypCNoPrtJNfBojf7RufOM4B/WpJHTySzwiFwGK87z1HtWz4I1BtK8aadeq23yrhQ30JFZkEIaQmmWsqrfTKvJBzgUAe0/GPTVntrfW4gN9m6xyZHLRzAFT+ZIrx+6hnitosjdDMdxPpXvWpz22s+GfD0t8yi21e0OnTueiyYzG34HFeV6d4c1bV9am8HvNBFc2zv5UT/AHpXzjYD0ziqAd4PuPh+4Gh+OdKdLadgF1e0ciWAngZHcD2r6X8J2Q8I6XYaTcXP9pWWUC3K52SLnMci47jjNfIF9pmoabqs+kX9s0M0bEOjjdxXp/w9+IepeHbEaFf3f9paYrBoo5G/ewN22H+76imlYD7L1iWf+2NL1KxlzLCzOUX+JSF4/IGqPjPxHZXelqsIAZlDE4x7VX0jUv7dXSbzSUlnjntVkjIXOw9GHHf2rmPH9hNpsiSyW8sAkPKsP9W/cf1qiTg/E2nCSye4c5zkivPbOzZblyAcbq9Q07QdX8TKYYt7Rg8EDg1Nc/DHUtMtzM0RPzZNDjYdjpfhDDaHUUEtvuGRyR719PajptnfeDjbQW6KWXGQMdq8e+DlhZQzCK5twHx1Ne8317p+naaNu3pkCpsM+W9a+Gk763LtQDLEgVb0jwxrnhy5SREcR5GT0wK9bupWuNRa7jjGwHJwKxPGfjCwt9Fa32/vsY469KYrmL4r1Wz/AOEZiLupn2nOTznFZXg7U7udHVNwXtXCwtd65rG072Td909q9o8KaRY6VpSvcYRiOc027iG22p6jDfEIjNiup0nxA883lXiKMdjWFqWuaVpEbTgoWIOOc1yFn4utbrXXdpVVCccGlygbvxCSx1K2dYlQEA9K+cbqP+zvELHGVDeleneMdYllvvJsJS4fgAd81xd34S8QThbie0fbIeDSuBnaux1eBEtIyXC44Fc0mnXVvqCw3ETby21cjHNew6DoEOiWy3N+oBIzh66TWNJ0FbfT/Fraer21lJvugP4oxy3X2BouOxzeiXl94G0K8jvbdotTVdkETkD7y53+mB1zXyf8bL0XvjGxuI33obbO71+dsn8TxXqXx3+Ksmp39zd2bCKW9iFtbRLn9zAo++fc9MV4T4umkn0vQJJmLSfYQrk/3tzH+op6DOZKFU344NR8HirgTfZ9PeqjLtYVlYAjwzFTxipoJR5uzNQdDx3pQcMD0xSA1FA27u1Q3UJeIFRlh8wP9K7/AOFnwq8S/FbXW0vw61tGLcZnuZ2+VB+dep+Nf2Ub/wAEeHW1O+8eaFC2MiC63RlzjouRVAfN0fzIGPUdaZMuVLY6DNWLyzk0vVp7F5InAPDwtuV/xqLJJwaAEt3woO7BHQ+ldzrHh5/EHgW18Racim9tVKzhRyyAc/jiuBT5LgjPBr2b4Q3geCWwbBUHJB5FAHkMDb0w3UcEHt9alQb763jBI3ShcjtzXonxN+H76Tdy+IdHhJtJjumhUfdbrmuC8Px/bvFOnRL0e4Xj8QKuwH15oytF4csoN7lUhQKrMSF45r0H4UCxPxVkS+jB8+wYxE9mQ4FcLbqsVjEnZUUfpU1rrD6P4x0e/Vijee1vx6SLj9CRV8oH17p22209gHBBOVzUdtaLd3TNKgYZ4zXk/hjxreXN4tnOSwD4zXsmn31tFbRu2BuGc1OorHPa94G03UJw8sCKOteUeM/hu1hOtzp0AIznivetR1KxMYZpuR0Irn7/AFrTZLQq5WTFUnzBY858G67/AGUUtL1PLK45xivUbPxPo0sAJkUE968B8d+ILQ3LCyXa4bGRXDw+KdRW5CmSUKD607BY+zTqFrPbL5MoIP0rA1jTNLurZpbkK59zXAeCfFVnJpCLcXIV9vRic1H4j8SRWsMmJwTyRzRYZieM7zTNGcG0Crjris0fEizn0X7C4UkjA968z8SaxcX19IjSsyls1grKykYJ/KqauK59G+E9VsraxaYEKXO7rTdYt9O1x97yhiT09a8Lh1/UI7YRRu4Ud81paRr98NQiDTMVB55pcqEez6R4Pis2E0QOMg4xVvxfaWj6AyBFLY549qtaV4ps08MrvkUuU7n2ritc8XxzM0SAEA8VPKO547rvh6U3Ekio23J7VyV1ps0MoBXv6V9A2QttUjIdUPrxWJrHgppJ/PjhJQ88CpsxnB/Dmwsj4hDajAHTp8w4rX8a+Do7nUftOl24EZ/uivTvCHg/SZYdrRBZQP1ru7XwZaRpiRcr0zQ9APCvAWlDTrsJcxsHrtNf1W9toNlsWC8dBXcz+D7C0la7iUMw57V5r4tv70Xbw29qzImc4FKxJqeD9cinnkGo3JWQdATiqvi3xNaWN+PKmypOAc5rxfW9bvbbUC0G9GzyM4rCnm1zWH3qZmC+nNMD6t0y8Ph7XNkrkhWx1rb8S+O4Z9M2QY346g1wmtF3v5Gd2Yk96w5GO/FK47E13q91PK7lsZ71Wtbl5LxfNYsCQOaim5NRL8rZBxRcLHt2heINPsNJSMqC2B070PLFrN9mBWUk9MV5r4fZp5gsrFh713+l/wCi3EZiAHI6ii4WOk/4QCzvbESzBDIR61X0zwnFpuovGNuOhHBru9DuZJtPBc9B6muQ8V6rdWUN3cQbRLgqGOeOPrRcZ4J8ZL3TLnxzDpNlET5OFkZBnJPrU3wvsZUvtUkSNPLEPk5bqM+lYOlRrqnivUru9/eSqHO4/Q12fw6UQ2GsFCRl80XA8Q8bbU8c6gWyQhPHauD1my+zaSdRZstMrcemBxXV+ObiX/hJrwlslpyCST61j+OViHgrT1WFFLMFLAnPP40gPPNXIi02ztycfuy2P1rlLcG81Ca4kUhIhgEjqa6HxSSl05XHyRDbwOOKy7aFU8NLKOWlf5sgVFwKLrl2J4AqmFzcfU1ZuGK4UBfriq8bN5n3jVAdj8NCU8ZC13DbKu7H0r3lFCqAOgr5o0vVrvRfEEF/YlBMqHG9citbUfil4wYkR30UOf8AnnEBiquB9FRgkcKx/CrULALycc96+U5PHXi26BMuu3fT+FsVUl8Q+IJTiTXL9geo8080XHc+vRNCv3pUX6mpVurX/n6i/wC+hXxqdS1Jz8+oXTfWQ0x7292k/bbj/v4aLhc+1I7y0GP9Li/77FXYbmBvuzIfoa+HFvr3H/H5cf8Afw1bt9V1VB8mp3i/SVhSC59xJKuQQ2fpzU3nHvkfUYr4mh8W+J7XC2+v6ig/6+GP8zWtafFHx5YOvleIrlwCOJcNn9KFoFz7CMnFQu53DPTOK+edA+Mvja4dUuriznGR9+AZ/Q167oXiG91OBWuIrcZXcdikc/nQ9QudISocgsM/WvcfhWx/sNFPH7vjP1rw5yXhDEkZHIHQ17h8MAP7BhwAv7vsPegqx0vj/wAMWvjX4c6z4YuSNt7bPHGT0VthCt+BIr8mtW0yXTtbudMuAwnt5TEwA/ukiv2I3Hy0OTwCfvH/ABr8wv2ltNtNJ/aZ8R2lhH5UUhE5HUhiOcE9qViDyiZ2SFlRTkA1jWNx5OpGR2BDNzk1tmFBZM4HzMDk1zgBFyFDEZOM9xU3A980YN4h+AOo2UbN9o0uUXELJyy4OT+ma5jxHcvqemWPjbS7prfUIisd0Y+GjnUbd59mHfpXV/A0G7vtQ0+dt0E0O1xgZPGPSuKsolj8YazoI5spBLGyEDOEyV7etWB1dx4t0D4jeDZbTxNAlp4ksIC9texDYJlVc/NjqeO9ct4S8Q6Jpgm07xVoceqaZO22SWL5J4O26Nv1rHvdJtU8EJrab1umuDC2CNpXOOmKybc74g5xkHHHFO4H3N+z5p2qaXMY9B1saz4XuS1xp14/+sspcfNC49COM16h42jbx/aTacLBLe+s4iz+shA5Ir5s/Yx1i9fx5q+gmT/Q3g88rkkhx3GTj9K+p/GMSadbRa3bDbdhGQt0DDHQ4oTFY4T4S6nbQI2lTWqiZJCpbHXnFe5XPh2y1HSjuiUZXPSvOvhDpNhd2pvZIMTO+4lWP96vYNZney0pkg4AGOSTVN3GePQaO2neKCtnkbW6AY71L4s1C/hkhiduCB3qa3lk/wCEklm3fOTnoK5/xheXE19GryEjcBU3A9L8Ox2b+Hka4ZNxXPJ9q8a+IumJPrb/AGZScnHyg11li86aXHsuZVBHIBHNa9lolhfJ5lyhdvU4/wAKLiseb+B9BeG8DyWrdRyQa7vxFAo0zKSbSBnA4rtrXQtOt9PBihCnHXA/wrkdXtozctGSducdBx+lCYWPBPEF/dtfyQvISgPrWNGJzlo1ce4rsfFen20WpyMFLEn+Kq/hqzguLh0lTK+laXCxiWEs41aEuWbDLjP1r6QsLiz/AOEVtLi/hXaijOQK8L1C1htddQQoANw/nXeanqt4fBywCQKgTHA56VkFjN8dX1peXIW02bVOfl5ryH4r/FmHTPCMHgyzLF1/e3rIeGA5WL3yfStjULu4gtb27WV2kijZ13EkZAJHFfKWv3dxfatLNcyb3lmZmOBzg0DKl9c3utaxJqeoOS7ksFHRB0C/hUOrSyTpaqxysUewe1SIigYx+lQXecBc8fQVFwESP9xjB6elZ86ESHg4rQAxGP8ACqd4qkD5Rx7UXArYPofypMH+6aDt2/cX8qbx/dX8qQHWeF/FPiHwrOL3w9q13YT9C9u20n6joRV/xP418W+NbkT+J9cvdSdAFQTSEqB/u1zFqAYBwB9BVuJFyP8ACncCvdQyPEuMnbzjGKjBZowuw5+lbMcSsMNyDweBVSSCOORgigcelFwM54yJA2016D8LbpoPFXlEEJIhrhZQNvQflW/4BmkXxnZbSB8wHA96tID6VWC2vbSS3uEWWJ1wUY9RXEaf8JdO034gR67a3IFsG3iD0bOa7exYmJSeuK0FOOev1rW4Fj5jjHAA61keJ5hBoMV4xCtbXUMwYnH8YzWvEdzDIAGegrnvHxMfw6upR8zbl+9yOtXzAeraFqdpp+pCaZTuKq4B75Ga6C8+JhuAtpbfJjgc4rzTVpWSW12gfPboxP8AwAdKm8LW8V3rqCYEjrioA7q58QaxJbFo5WwR61zw1vWJdRNvLIQD1r1LUtIsbXwsssUZDFe7E15KWLeKgjYI3gdPepTsBoXHhwSzrJKC+7BORVbxB4csoLCJrdMSHrgV6/o+k2U+nCSRMkKOw/wrivHFtDaTDyY1HPUiq5kBx+maRcpsdJSo469qZ4tR4LZQzlzxyDzW9p87tagHH1xVLUbGG+kxcF2/Gi4HmEiTTSnbG34iuz8IeCrXWImnnfb9a7Wy8JaKumCXyG34zkkf4VxV1c3Gm3ksNpM6ICcAGnzCsZ3ifSYNIvzbQsG7cc5puh+GdT1G5D28TDPT5adEDe6kJbpmkbP8VfQ/w30yyexjJhUHA5AFHOgseMXGl6rparHeFlQHuDXUaF4RsNTs2vpJCSB0rovi9aQRIAqDvzjmvMNI1fULOzkiguGCcjBNK4WE1TV18O69LBFkqp9K2rH4h272JjlgJbbXnF2DqXiJjdsz5b196vTWFvbMnlA/iaLoZ3mi67fPq3n2sLbGYYA+tew6fJe32keZMDHxnniuT+G+nWk+jK8kQJAz0rstSma2tRFCFVcY4WobTA46/wDFMWnXcltNhudoya09N0/TtU097qSKMmRT94YryzxvkXLy723bs10nw61K8uLFIJJSUxjFK4rHJ/EP4e2caS30BjU5JwK5TwTe6FpsdzBqCIWBwMmvRfiZJL5Ri81wpB6HFfP+pr9nuT5bNyecmi4WP//Z"            # a foto de fundo do Theus (fundo_theus.jpg), posta aqui pelo montar.py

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
ACCENT_FG = "white"     # texto em cima da cor cheia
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
APP_VERSION = "1.0.20"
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
                             fill=(ACCENT_FG if self.enabled else TEXT) if on else MUTED if self.enabled else FAINT)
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
        self.foto = None         # (Foto, lado, escuro): só com a aba Personalizar
        self.vidro = GLASS_ALPHA
        self.efeito = "estrelas"
        self._foto_base = None   # (chave, pixels) da foto já no tamanho da janela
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
                                       outline="", tags=("star", f"L{li}"),
                                       state="hidden" if self.efeito == "nada" else "normal")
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

    def tema(self, foto, vidro, efeito, blobs):
        """Troca foto, vidro, animação e nebulosa. Refaz o fundo na hora."""
        self.foto, self.vidro, self.BLOBS = foto, vidro, blobs
        if efeito != self.efeito:
            self.efeito = efeito
            self.itemconfig("star", state="hidden" if efeito == "nada" else "normal")
            self.itemconfig("meteor", state="hidden")
            self.meteor = None
        self._foto_base = self._glow_key = None
        self._glow_cache.clear()
        self._base_cache.clear()
        if self.w > 10:
            self._make_glow()

    def _make_glow(self):
        import math
        self._glow_job = None
        w, h = max(2, self.w), max(2, self.h)
        key = (self.w, self.h, tuple(self.panels))
        if self.foto:
            foto, lado, escuro = self.foto
            if not self._foto_base or self._foto_base[0] != (w, h):
                self._foto_base = (w, h), foto.fundo(w, h, lado, escuro)
            if len(self._glow_cache) > 5:
                self._glow_cache.clear()
            self._glow_cache[key] = tk.PhotoImage(data=foto.com_vidro(self._foto_base[1], w, h, self.panels, self.vidro), format="PPM")
            self._show_glow(key)
            return
        st = self.GLOW_STEP
        gw, gh = w // st + 1, h // st + 1
        px = list(self._nebula(gw, gh))   # só as linhas que os cartões tocam viram cópia editável
        # vidro: mistura a cor do vidro por cima do que está atrás, com borda suave
        gr, gg, gb = hex_rgb(GLASS)
        A = self.vidro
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
                if self.efeito == "nada":
                    break
                neve = self.efeito == "neve"         # cai devagar, quase reta; a estrela anda de lado
                acc = self._acc[li]
                acc[0] += layer[0] * sc * (0.35 if neve else 1)
                acc[1] += layer[0] * sc * (2.6 if neve else 0.18)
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
                        self.itemconfig(sid, fill=mix(col, GLASS, self.vidro) if now_behind else col)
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
        if self.efeito != "estrelas":
            return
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
            fade *= 1 - self.vidro          # atrás do vidro, fica apagada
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
FOTO_SITE = "https://samufado.painel-staff.workers.dev/api/fakevoice/foto"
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

    # Antes o licenca.json era regravado por cima: se o PC desligava no meio, a key sumia e o app pedia de novo
    # (28/12/2026). Agora grava num arquivo novo e troca, e guarda uma reserva. Igual nos 4 apps (Comum\ArquivoSeguro.cs).
    _trava = threading.RLock()     # a janela e as checagens de fundo mexem no mesmo arquivo
    _ultimo = None                 # último conteúdo bom, com o app aberto

    @staticmethod
    def _reserva():
        return os.path.join(APP_DIR, "licenca-reserva.json")

    @staticmethod
    def _abrir(arquivo):
        """None se o arquivo não existir, estiver cortado ou sem key."""
        try:
            with open(arquivo, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) and d.get("key") else None
        except (OSError, ValueError):
            return None

    @staticmethod
    def _trocar(arquivo, texto):
        os.makedirs(APP_DIR, exist_ok=True)
        novo = f"{arquivo}.{os.getpid()}.tmp"
        try:
            with open(novo, "w", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
            for i in range(6):
                try:
                    os.replace(novo, arquivo)
                    return
                except PermissionError:                      # antivírus ou outra cópia do app com o arquivo aberto
                    if i == 5:
                        raise
                    time.sleep(0.04)
        finally:
            try:
                os.remove(novo)
            except OSError:
                pass

    @classmethod
    def ler(cls):
        with cls._trava:
            return cls._abrir(cls._arquivo()) or cls._abrir(cls._reserva()) or (dict(cls._ultimo) if cls._ultimo else None)

    @classmethod
    def gravar(cls, d):
        with cls._trava:
            cls._ultimo = dict(d)
            texto = json.dumps(d)
            try:
                cls._trocar(cls._arquivo(), texto)
            except OSError as e:
                log_fv(f"Licença (gravar): {e}")
            r = cls._abrir(cls._reserva()) or {}
            if r.get("key") != d.get("key") or r.get("token") != d.get("token"):
                try:
                    cls._trocar(cls._reserva(), texto)
                except OSError as e:
                    log_fv(f"Licença (reserva): {e}")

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
        with cls._trava:
            cls.atual = cls._ler_valida()
            return cls.atual is not None

    @classmethod
    def _ler_valida(cls):
        s = cls.ler()
        if not s or not s.get("token"):
            return None
        agora = int(time.time() * 1000)
        if s.get("visto", 0) > 0 and agora < s["visto"] - 3_600_000:
            return None                                      # relógio voltou: pede checagem online
        d, _m = cls.conferir(s["token"], agora)
        if d is None:
            return None
        if agora > s.get("visto", 0):
            s["visto"] = agora
            cls.gravar(s)
        return d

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
            with cls._trava:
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
            with cls._trava:
                cls.atual = None
                s = cls.ler()
                if s:
                    s["token"] = ""                          # a key fica salva pra não ter que colar de novo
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
INS_MODOS = (("variedade", "Variedade"), ("tempo", "Tempo de jogo"), ("orbs", "Void"))
INS_TEXTO = {"variedade": (
             "Mostra 100 jogos diferentes no seu perfil, um por minuto, pra tentar ganhar a insígnia de variedade de jogos. "
             "Leva cerca de 1h40."),
             "tempo": "Mostra um jogo só no seu perfil e soma o tempo que passar de verdade, pra tentar ganhar a insígnia de "
                      "tempo de jogo. Pare quando quiser.",
             "orbs": "Manda orbs seus pro Void do Discord, pra ganhar a insígnia Vazio. Gasta orbs de verdade, da "
                     "conta aberta no Discord, e não tem volta."}
INS_CONFIG = ("Configurações > Dados e privacidade > “Utilizar dados para personalizar minha experiência no Discord”. "
              "Com essa opção desligada, os jogos não contam.")
INS_ANTES = ("Feche os jogos abertos. Enquanto roda, seus amigos veem os jogos passando no seu perfil. "
             "Deixe o Fake Voice e o Discord abertos: se parar no meio, dá pra continuar de onde estava até fechar o Fake Voice.")
# o Void (1.0.17): textos próprios, porque gasta orbs de verdade. Uma confirmação = um envio, nunca repete sozinho
ORBS_CONFIG = ("Eles somem da sua conta e o Fake Voice não consegue devolver. Níveis da insígnia: Eclipse (1 orb), Meteorito (500), "
               "Cometas (1.000), Aurora (5.000), Protoestrela (10.000).")
ORBS_ANTES = ("Confira se o Discord está na conta certa e se ela tem os orbs. O app pergunta antes de enviar e envia uma vez só.")
ORBS_AVISOS = (
    "Fazer isso por um script é contra os Termos do Discord e pode dar ban.",
    "A insígnia já apareceu pra quem testou, mas não é garantida: o Discord pode mudar isso a qualquer hora.",
)
INS_AVISOS = (
    "Simular jogos é contra os Termos do Discord e pode dar ban. Teste primeiro em uma conta secundária.",
    "Não é garantido: o Discord ainda não liberou essas insígnias pra todo mundo, e podem levar 24 horas ou mais pra aparecer.",
)


ORBS_MAX = 9_999_999


def ler_orbs(texto):
    """Quantos orbs a pessoa escreveu ("500", "1.000"), ou None se não for um número inteiro de 1 pra cima."""
    t = texto.strip()
    if not re.fullmatch(r"[0-9]{1,9}|[0-9]{1,3}(\.[0-9]{3})+", t):
        return None
    n = int(t.replace(".", ""))
    return n if 1 <= n <= ORBS_MAX else None


def orbs_texto(n):
    return "1 orb" if n == 1 else f"{n:,} orbs".replace(",", ".")


def _ler_js(nome):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), nome), encoding="utf-8") as f:
        return f.read()


def ler_script():
    return pintar_painel(SCRIPT_JS if SCRIPT_JS is not None else _ler_js("fakevoice.js"))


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
                feitos = self.ins_feitos
                self.ins_feitos = {**feitos, "tentou": True}        # antes de pôr: o Void nunca pode ir duas vezes
                self._js(sessao, f"window.__fvInsFeitos = {json.dumps(feitos)};\n{self.ins_js}")
            self._ins_na_pagina = True
            e = json.loads(self._js(sessao, "JSON.stringify(window.__fvInsignias.estado())"))
        except (RuntimeError, TypeError, ValueError) as erro:
            log_fv(f"Insígnias: {type(erro).__name__}: {erro}")
            e = {"fase": "erro", "msg": "Não funciona nesta versão do Discord."}
        if e.get("conta"):
            self.ins_feitos = {k: e[k] for k in ("conta", "ids", "min", "modo")} | {"preso": True, "tentou": True}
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


# ---------- aba Atividade ----------
# Mostra no perfil uma atividade com o nome e os textos da pessoa, pelo canal local que o Discord oferece aos jogos
# (Rich Presence). Não lê o token nem mexe na conta. Precisa do ID de um aplicativo que a própria pessoa cria no site.
ATIV_ARQ = os.path.join(APP_DIR, "atividade.json")
ATIV_CANO = "\\\\.\\pipe\\discord-ipc-"
ATIV_SITE = "https://discord.com/developers/applications"
ATIV_TIPOS = (("0", "Jogando"), ("2", "Ouvindo"), ("3", "Assistindo"), ("5", "Competindo"))
ATIV_CAMPOS = {"nome": "Nome da atividade", "linha1": "Primeira linha (opcional)", "linha2": "Segunda linha (opcional)",
               "comeco": "Começo: 5h30 ou a data", "fim": "Fim (opcional)", "id": "ID do aplicativo"}
ATIV_TEMPOS = (("zero", "Do zero"), ("relogio", "Relógio"), ("escolher", "Escolher"), ("nada", "Nenhum"))
ATIV_ICONE = "O ícone que aparece na call só dá pra trocar no site, em “App Icon”."
ATIV_FOTO = "A foto fica num link na internet, senão o Discord não mostra."
ATIV_PASSOS = ("1. Abra o site, entre na sua conta e clique em “New Application”.\n"
               "2. Dê um nome e crie. Copie o “Application ID” e cole aqui.\n"
               "Só na primeira vez: depois você troca tudo por aqui.")
ATIV_DICA = "Escreva o que quer mostrar no seu perfil e clique em Mostrar."
ATIV_ESTADOS = {"parada": ("Desligada", FAINT), "abrindo": ("Conectando…", YELLOW), "esperando": ("Esperando o Discord", YELLOW),
                "no_ar": ("No seu perfil", GREEN)}


def ativ_ler():
    d = {}
    try:
        with open(ATIV_ARQ, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        pass
    d = d if isinstance(d, dict) else {}
    a = {k: str(d.get(k) or "") for k in ATIV_CAMPOS}
    # só a foto enviada pelo app: na 1.0.11 a pessoa colava um link, e quase nenhum servia
    a["imagem"] = d["imagem"] if str(d.get("imagem") or "").startswith(FOTO_SITE + "/") else ""
    return {**a, "tipo": d["tipo"] if d.get("tipo") in dict(ATIV_TIPOS) else "0", "ligada": d.get("ligada") is True,
            "tempo": d["tempo"] if d.get("tempo") in dict(ATIV_TEMPOS) else "zero"}


def ativ_gravar(a):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(ATIV_ARQ, "w", encoding="utf-8") as f:
        json.dump(a, f, ensure_ascii=False)


def ativ_hora(texto, lado):
    """Data ("24/12/2026 00:59") ou duração a partir de agora ("5h30"; lado -1: atrás, 1: à frente), em segundos. None: não entendi."""
    m = re.fullmatch(r"(\d{1,5}) ?h ?(?:(\d{1,2}) ?(?:m|min)?)?", texto.lower())
    if m:
        return int(time.time()) + lado * (int(m[1]) * 3600 + int(m[2] or 0) * 60)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?: (\d{1,2}):(\d{2})(?::(\d{2}))?)?", texto)
    try:
        d, mes, ano, h, mi, s = (int(v or 0) for v in m.groups())
        return int(datetime.datetime(ano, mes, d, h, mi, s).timestamp()) if ano >= 2000 else None
    except (AttributeError, ValueError, OSError, OverflowError):
        return None


def ativ_tempo(a, inicio):
    """O tempo que o Discord mostra: {} (nenhum), ou começo e fim."""
    if a["tempo"] == "nada":
        return {}
    if a["tempo"] == "relogio":                      # contando desde a meia-noite, fica igual à hora do PC
        return {"start": int(datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp())}
    if a["tempo"] == "escolher":
        return {k: ativ_hora(a[de], 0) for k, de in (("start", "comeco"), ("end", "fim")) if a[de]}
    return {"start": inicio}


def ativ_arrumar(a):
    """Limpa o que a pessoa escreveu. Devolve (atividade, o que está errado ou None)."""
    a = {**a, **{k: " ".join(a[k].split()) for k in ATIV_CAMPOS}}
    m = re.search(r"(?<!\d)\d{17,20}(?!\d)", a["id"])          # aceita o endereço inteiro da página também
    if not a["id"]:
        return a, "Falta o ID do aplicativo. É só seguir os passos ali embaixo."
    if not m:
        return a, "Esse ID não parece certo: são de 17 a 20 números."
    a["id"] = m[0]
    if not a["nome"]:
        return a, "Escreva o nome da atividade."
    for k, nome in (("nome", "O nome"), ("linha1", "A primeira linha"), ("linha2", "A segunda linha")):
        if a[k] and not 2 <= len(a[k]) <= 128:
            return a, f"{nome} precisa ter de 2 a 128 letras."
    if a["tempo"] == "escolher":
        if not a["comeco"]:
            return a, "Escreva o começo do tempo: 5h30 (já mostra 5 horas e meia) ou 24/12/2026 00:59."
        for k, nome, lado in (("comeco", "começo", -1), ("fim", "fim", 1)):
            if not a[k]:
                continue
            quando = ativ_hora(a[k], lado)
            if quando is None:
                return a, f"Não entendi o {nome} do tempo. Escreva assim: 5h30 ou 24/12/2026 00:59."
            if (quando - time.time()) * lado < -1:
                return a, "O começo do tempo precisa ser no passado." if lado < 0 else "O fim do tempo precisa ser no futuro."
            a[k] = time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(quando))      # vira data: não recomeça ao reabrir o app
    return a, None


def ativ_enviar_foto(jpg):
    """Guarda a foto no site (vazia: apaga a que está lá) e devolve o link. Uma por key."""
    code, raw = Licenca._post(FOTO_SITE, {"key": Licenca.key_salva() or "", "hwid": lic_hwid(),
                                          "jpg": base64.b64encode(jpg).decode()}, 30)
    try:
        j = json.loads(raw.decode("utf-8"))
    except ValueError:
        j = {}
    if code != 200 or not j.get("ok"):
        raise ValueError(j.get("msg") or f"O site respondeu {code}. Tente de novo daqui a pouco.")
    return f"{FOTO_SITE}/{j['id']}.jpg" if j.get("id") else ""


def ativ_dono(cano):
    """De qual Discord é o cano: "normal", "ptb", "canary" ou "" (não deu pra saber)."""
    import msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    pid = wintypes.DWORD()
    if not k.GetNamedPipeServerProcessId(wintypes.HANDLE(msvcrt.get_osfhandle(cano.fileno())), ctypes.byref(pid)):
        return ""
    h = k.OpenProcess(0x1000, False, pid.value)      # só consulta o nome do programa
    if not h:
        return ""
    try:
        nome, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if not k.QueryFullProcessImageNameW(h, 0, nome, ctypes.byref(n)):
            return ""
    finally:
        k.CloseHandle(h)
    exe = os.path.basename(nome.value).lower()
    return next((c for c, d in DISCORDS.items() if d.exe.lower() == exe), "")


class Atividade(threading.Thread):
    """Fica conectada enquanto a atividade aparece (o Discord tira do perfil quando a conexão fecha).
    avisar(quem, fase, texto) é chamado fora da tela."""

    def __init__(self, dados, avisar):
        super().__init__(daemon=True)
        self.dados, self.avisar = dados, lambda *x: avisar(self, *x)
        self.mudou, self.fim = threading.Event(), threading.Event()
        self.inicio = int(time.time())
        self.cano, self.de, self.conta = None, "", ""        # de: qual Discord; conta: o usuário que está nele

    def trocar(self, dados):
        self.dados = dados
        self.mudou.set()

    def parar(self):
        self.fim.set()
        self.mudou.set()

    def _mandar(self, op, d):
        corpo = json.dumps(d).encode("utf-8")
        self.cano.write(struct.pack("<II", op, len(corpo)) + corpo)

    def _tem(self):
        """Quantos bytes esperam no cano. OSError se o Discord fechou. (Ler sem olhar antes travaria.)"""
        import msvcrt
        from ctypes import wintypes
        n = wintypes.DWORD()
        k = ctypes.windll.kernel32
        if not k.PeekNamedPipe(wintypes.HANDLE(msvcrt.get_osfhandle(self.cano.fileno())), None, 0, None, ctypes.byref(n), None):
            raise OSError("o Discord fechou a conexão")
        return n.value

    def _ler(self, n, t):
        dados, ate = b"", time.time() + t
        while len(dados) < n:
            tem = self._tem()
            if tem:
                dados += self.cano.read(min(tem, n - len(dados)))
            elif time.time() > ate:
                raise OSError("o Discord não respondeu")
            else:
                time.sleep(0.03)
        return dados

    def _receber(self, t=8):
        op, n = struct.unpack("<II", self._ler(8, t))
        if n > 1 << 20:
            raise OSError("resposta estranha do Discord")
        return op, json.loads(self._ler(n, t) or b"{}")

    def _resposta(self, nonce=None):
        ate = time.time() + 10
        while time.time() < ate:
            op, d = self._receber()
            if op == 3:                              # ping: o Discord quer saber se ainda estamos aqui
                self._mandar(4, d)
            elif op == 2:
                invalido = d.get("code") == 4000
                raise (ValueError if invalido else OSError)(
                    "O Discord não achou esse ID. Confira o “Application ID” no site." if invalido else str(d.get("message")))
            elif nonce is None or d.get("nonce") == nonce:
                return d
        raise OSError("o Discord não respondeu")

    def _conectar(self):
        """True se conectou. Normal, PTB e Canary abertos juntos usam um cano cada, e podem estar em contas diferentes:
        primeiro o Discord escolhido no app, depois os outros."""
        quer, achados = ler_escolha(), []
        try:
            for i in range(10):
                try:
                    cano = open(f"{ATIV_CANO}{i}", "r+b", buffering=0)
                except OSError:
                    continue
                achados.append((ativ_dono(cano), cano))
            achados.sort(key=lambda x: x[0] != quer)
            while achados:
                self.de, self.cano = achados.pop(0)
                try:
                    self._mandar(0, {"v": 1, "client_id": self.dados["id"]})
                    d = self._resposta().get("data") or {}
                    self.conta = str((d.get("user") or {}).get("username") or "")
                    return True
                except OSError as e:
                    log_fv(f"Atividade: {e}")
                    self._soltar()
        finally:
            for _de, cano in achados:
                cano.close()
        return False

    def _abriu_o_escolhido(self):
        """True se está em outro Discord e o escolhido no app está aberto."""
        quer = ler_escolha()
        if self.de == quer:
            return False
        for i in range(10):
            try:
                with open(f"{ATIV_CANO}{i}", "r+b", buffering=0) as cano:
                    if ativ_dono(cano) == quer:
                        return True
            except OSError:
                continue
        return False

    def _onde(self):
        nome = DISCORDS[self.de].nome if self.de else "Discord"
        return f"Na conta {self.conta} ({nome}). " if self.conta else ""

    def _soltar(self):
        cano, self.cano = self.cano, None
        if cano is not None:
            try:
                cano.close()
            except OSError:
                pass

    def _pedir(self, atividade):
        nonce = os.urandom(8).hex()
        self._mandar(1, {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": atividade}, "nonce": nonce})
        return self._resposta(nonce)

    def _mostrar(self):
        a = self.dados
        ativ = {"name": a["nome"], "type": int(a["tipo"]), "instance": False}
        self.dia = datetime.date.today()
        tempo = ativ_tempo(a, self.inicio)
        if tempo:
            ativ["timestamps"] = tempo
        for de, para in (("linha1", "details"), ("linha2", "state")):
            if a[de]:
                ativ[para] = a[de]
        if a["imagem"]:
            ativ["assets"] = {"large_image": a["imagem"]}
        d = self._pedir(ativ)
        if d.get("evt") == "ERROR":                  # Discord que não aceita trocar o nome: vai com o nome do site
            erro = str((d.get("data") or {}).get("message"))
            log_fv(f"Atividade: {erro}")
            d = self._pedir({k: v for k, v in ativ.items() if k != "name"})
            if d.get("evt") == "ERROR":
                raise ValueError(f"O Discord recusou: {erro}")
        nome = (d.get("data") or {}).get("name")
        if nome and nome != a["nome"]:
            return self._onde() + f"O Discord manteve o nome “{nome}”. Pra trocar, mude o nome do aplicativo no site."
        return self._onde() + "Aparece enquanto o Fake Voice e o Discord estiverem abertos."

    def run(self):
        try:
            while not self.fim.is_set():
                self.mudou.clear()
                ident = self.dados["id"]
                try:
                    if not self._conectar():
                        self.avisar("esperando", "Abra o Discord. Assim que ele abrir, a atividade aparece sozinha.")
                        self.mudou.wait(5)
                        continue
                    self.avisar("no_ar", self._mostrar())
                    olhar = time.time() + 5
                    while not self.fim.is_set() and self.dados["id"] == ident:
                        if time.time() > olhar:
                            if self._abriu_o_escolhido():
                                break
                            olhar = time.time() + 5
                        virou = self.dados["tempo"] == "relogio" and self.dia != datetime.date.today()
                        if self.mudou.wait(1) or virou:
                            self.mudou.clear()
                            if self.fim.is_set() or self.dados["id"] != ident:
                                break
                            self.avisar("no_ar", self._mostrar())
                        while self._tem():
                            op, d = self._receber()
                            if op == 3:
                                self._mandar(4, d)
                            elif op == 2:
                                raise OSError("o Discord fechou a conexão")
                    self._pedir(None)                # tira do perfil na hora
                except OSError as e:
                    log_fv(f"Atividade: {e}")
                    self.fim.wait(2)
                finally:
                    self._soltar()
            self.avisar("parada", ATIV_DICA)
        except ValueError as e:                      # ID errado ou texto recusado: tentar de novo não adianta
            self.avisar("erro", str(e))


# ---------- aba Personalizar (de todos desde a 1.0.14; antes, só do Theus) ----------
# Quem já começa com o visual da TEMA_INICIAL: sha256 do dono que o painel de keys mostra (o ID do Discord). Os outros começam no rosa.
TEMA_DE = {"e565f9e0494676bb98bc0d4896e71d7a50ca25779c694000651abb07da6c369a"}
TEMA_ARQ = os.path.join(APP_DIR, "tema.json")
TEMA_FOTO = os.path.join(APP_DIR, "fundo-escolhido")       # cópia da foto da pessoa (pode apagar a original)
TEMA_PADRAO = {"cor": ACCENT, "fundo": "espaco", "luz": "media", "lado": "centro", "vidro": "leve", "efeito": "estrelas", "frase": ""}
TEMA_INICIAL = {**TEMA_PADRAO, "cor": "#e5263a", "fundo": "arte", "efeito": "neve"}
TEMA_CORES = ("#ff2a85", "#e5263a", "#ff7a1a", "#f5c518", "#22c55e", "#12b5cb", "#3b82f6", "#8b5cf6", "#d4d7de")
TEMA_OPCOES = {
    "fundo": ("Imagem", (("espaco", "Espaço"), ("arte", "Anime"), ("foto", "Escolher..."))),
    "luz": ("Brilho", (("escura", "Escuro"), ("media", "Médio"), ("clara", "Claro"))),
    "lado": ("Parte que aparece", (("esquerda", "Esquerda"), ("centro", "Centro"), ("direita", "Direita"))),
    "vidro": ("Cartões", (("leve", "Leves"), ("medio", "Médios"), ("forte", "Fortes"))),
    "efeito": ("Animação", (("estrelas", "Estrelas"), ("neve", "Neve"), ("nada", "Nenhuma"))),
}
TEMA_LUZ = {"escura": 0.76, "media": 0.6, "clara": 0.46}        # quanto escurece a foto
TEMA_VIDRO = {"leve": 0.38, "medio": 0.62, "forte": 0.85}
TEMA_VIDRO_FOTO = {"leve": 0.52, "medio": 0.7, "forte": 0.88}      # em cima de foto, o texto precisa de mais
SUAVE = "#b9bdc8"       # no lugar do cinza (MUTED) em cima da foto
TEMA_LADO = {"esquerda": 0.0, "centro": 0.5, "direita": 1.0}
TEMA_FRASE_MAX = 70
SUB = "Você aparece mutado ou ensurdecido e continua ouvindo a call."


def tema_inicial():
    dono = str((Licenca.perfil_salvo() or {}).get("dono") or "").strip()
    return dict(TEMA_INICIAL if hashlib.sha256(dono.encode("utf-8")).hexdigest() in TEMA_DE else TEMA_PADRAO)


def tema_ler():
    """O tema salvo; o que faltar ou vier estragado fica com o valor inicial."""
    t = tema_inicial()
    try:
        with open(TEMA_ARQ, encoding="utf-8") as f:
            d = json.load(f)
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get("cor"))):
            t["cor"] = d["cor"]
        for k, (_nome, itens) in TEMA_OPCOES.items():
            if d.get(k) in dict(itens):
                t[k] = d[k]
        t["frase"] = " ".join(str(d.get("frase") or "").split())[:TEMA_FRASE_MAX]
    except (OSError, ValueError, AttributeError):
        pass
    return t


def tema_gravar(t):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(TEMA_ARQ, "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False)


def luminancia(cor):
    r, g, b = ((v / 255) ** 2.2 for v in hex_rgb(cor))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def tema_cores(cor):
    """As cores que saem da escolhida: (cheia, clara, apagada, texto em cima). O rosa do app fica como sempre foi."""
    if cor.lower() == TEMA_PADRAO["cor"]:
        return cor, "#ff5fa3", "#5c1434", "white"
    if luminancia(cor) < 0.06:                      # escura demais: não daria pra ver os botões no preto
        while luminancia(cor) < 0.06:
            cor = mix(cor, "#ffffff", 0.08)
    clara = mix(cor, "#ffffff", 0.25)
    while luminancia(clara) < 0.25:                 # também é cor de texto
        clara = mix(clara, "#ffffff", 0.1)
    return cor, clara, mix(BG, cor, 0.36), "#0b0b0d" if luminancia(cor) > 0.36 else "white"


def pintar_painel(js):
    """O painel dentro do Discord na mesma cor do app."""
    if ACCENT.lower() == TEMA_PADRAO["cor"]:
        return js
    for de, para in (("#ff2a85", ACCENT), ("#ff4da6", ACCENT_HOVER), ("#ff85c1", ACCENT_HOVER),
                     ("#26111c", mix(BG, ACCENT, 0.15)), ("rgba(255,42,133,", "rgba(%d,%d,%d," % hex_rgb(ACCENT))):
        js = js.replace(de, para)
    return js


class Foto:
    """Foto de fundo pelo GDI+ do Windows (o Tk sozinho não abre JPG). Lê JPG, PNG, BMP e GIF (parado)."""
    _ligado = False
    MAIOR = 2560

    def __init__(self, dados):
        self.g = g = ctypes.WinDLL("gdiplus")
        P, F, I = ctypes.c_void_p, ctypes.c_float, ctypes.c_int
        for nome, args in (("GdipCreateBitmapFromStream", (P, P)), ("GdipDisposeImage", (P,)), ("GdipGetImageWidth", (P, P)),
                           ("GdipGetImageHeight", (P, P)), ("GdipImageRotateFlip", (P, I)), ("GdipGetImageGraphicsContext", (P, P)),
                           ("GdipCreateBitmapFromScan0", (I, I, I, I, P, P)), ("GdipDeleteGraphics", (P,)),
                           ("GdipSetInterpolationMode", (P, I)), ("GdipSetPixelOffsetMode", (P, I)), ("GdipSetSmoothingMode", (P, I)),
                           ("GdipDrawImageRect", (P, P, F, F, F, F)), ("GdipCreateSolidFill", (ctypes.c_uint32, P)),
                           ("GdipDeleteBrush", (P,)), ("GdipFillRectangle", (P, P, F, F, F, F)), ("GdipGraphicsClear", (P, ctypes.c_uint32)),
                           ("GdipCreatePath", (I, P)), ("GdipDeletePath", (P,)), ("GdipFillPath", (P, P, P)), ("GdipClosePathFigure", (P,)),
                           ("GdipAddPathArc", (P, F, F, F, F, F, F)), ("GdipGetPropertyItemSize", (P, ctypes.c_uint32, P)),
                           ("GdipGetPropertyItem", (P, ctypes.c_uint32, ctypes.c_uint32, P))):
            getattr(g, nome).argtypes = args
        if not Foto._ligado:
            class Entrada(ctypes.Structure):
                _fields_ = [("v", ctypes.c_uint32), ("cb", P), ("a", I), ("b", I)]
            self._ok(g.GdiplusStartup(ctypes.byref(P()), ctypes.byref(Entrada(1, None, 0, 0)), None))
            Foto._ligado = True
        sh = ctypes.WinDLL("shlwapi").SHCreateMemStream
        sh.restype, sh.argtypes = P, (ctypes.c_char_p, ctypes.c_uint32)
        fluxo, img = sh(dados, len(dados)), P()
        if not fluxo:
            raise ValueError("arquivo vazio")
        try:
            self._ok(g.GdipCreateBitmapFromStream(fluxo, ctypes.byref(img)))
            try:
                self._girar(img)
                w, h = ctypes.c_uint32(), ctypes.c_uint32()
                g.GdipGetImageWidth(img, ctypes.byref(w))
                g.GdipGetImageHeight(img, ctypes.byref(h))
                k = min(1, self.MAIOR / max(w.value, h.value))
                self.w, self.h = max(1, round(w.value * k)), max(1, round(h.value * k))
                self.px = self._tela(self.w, self.h, lambda gr: self._ok(g.GdipDrawImageRect(gr, img, 0, 0, self.w, self.h)))
            finally:
                g.GdipDisposeImage(img)
        finally:
            solta = ctypes.cast(ctypes.cast(fluxo, ctypes.POINTER(P))[0], ctypes.POINTER(P))[2]      # IUnknown::Release
            ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(solta)(fluxo)

    @staticmethod
    def _ok(st):
        if st:
            raise ValueError(f"o Windows não abriu a imagem (GDI+ {st})")

    def _girar(self, img):
        """Foto de celular vem deitada, com a rotação anotada nela."""
        n = ctypes.c_uint32()
        if self.g.GdipGetPropertyItemSize(img, 0x0112, ctypes.byref(n)) or n.value < 26:
            return
        b = ctypes.create_string_buffer(n.value)
        if self.g.GdipGetPropertyItem(img, 0x0112, n, b) == 0:
            onde = ctypes.cast(ctypes.byref(b, 16), ctypes.POINTER(ctypes.c_void_p))[0]
            giro = {3: 2, 6: 1, 8: 3}.get(ctypes.cast(onde, ctypes.POINTER(ctypes.c_uint16))[0])
            if giro:
                self.g.GdipImageRotateFlip(img, giro)

    def _tela(self, w, h, desenhar, copia=None):
        """Desenha numa imagem nova w x h (ou por cima de uma cópia) e devolve os pixels BGR, linhas de 4 em 4 bytes."""
        g, passo = self.g, (w * 3 + 3) & ~3
        px = ctypes.create_string_buffer(copia, passo * h) if copia else ctypes.create_string_buffer(passo * h)
        bmp, gr = ctypes.c_void_p(), ctypes.c_void_p()
        self._ok(g.GdipCreateBitmapFromScan0(w, h, passo, 0x21808, px, ctypes.byref(bmp)))
        try:
            self._ok(g.GdipGetImageGraphicsContext(bmp, ctypes.byref(gr)))
            try:
                if not copia:
                    g.GdipGraphicsClear(gr, 0xff000000)
                g.GdipSetInterpolationMode(gr, 7)
                g.GdipSetPixelOffsetMode(gr, 4)
                g.GdipSetSmoothingMode(gr, 4)
                desenhar(gr)
            finally:
                g.GdipDeleteGraphics(gr)
        finally:
            g.GdipDisposeImage(bmp)
        return px.raw

    def _pincel(self, cor, alfa):
        r, gg, b = hex_rgb(cor)
        p = ctypes.c_void_p()
        self._ok(self.g.GdipCreateSolidFill(int(alfa * 255) << 24 | r << 16 | gg << 8 | b, ctypes.byref(p)))
        return p

    def jpg(self, lado):
        """O meio da foto, num quadrado de até lado x lado, em JPG."""
        lado = min(lado, max(self.w, self.h))
        k = lado / min(self.w, self.h)
        dw, dh = self.w * k, self.h * k
        g, P = self.g, ctypes.c_void_p

        def desenhar(gr):
            bmp = P()
            self._ok(g.GdipCreateBitmapFromScan0(self.w, self.h, (self.w * 3 + 3) & ~3, 0x21808, self.px, ctypes.byref(bmp)))
            g.GdipDrawImageRect(gr, bmp, (lado - dw) / 2 - 1, (lado - dh) / 2 - 1, dw + 2, dh + 2)
            g.GdipDisposeImage(bmp)
        px, bmp = self._tela(lado, lado, desenhar), P()
        self._ok(g.GdipCreateBitmapFromScan0(lado, lado, (lado * 3 + 3) & ~3, 0x21808, px, ctypes.byref(bmp)))
        arq = os.path.join(APP_DIR, "foto-atividade.jpg")
        os.makedirs(APP_DIR, exist_ok=True)
        try:
            g.GdipSaveImageToFile.argtypes = (P, ctypes.c_wchar_p, ctypes.c_char_p, P)
            codec = bytes.fromhex("01f47c55041ad3119a730000f81ef32e")        # o salvador de JPG do Windows
            self._ok(g.GdipSaveImageToFile(bmp, arq, codec, None))
        finally:
            g.GdipDisposeImage(bmp)
        with open(arq, "rb") as f:
            return f.read()

    def fundo(self, w, h, lado, escuro):
        """A foto cobrindo a janela toda, já escurecida."""
        k = max(w / self.w, h / self.h)
        dw, dh = self.w * k, self.h * k

        def desenhar(gr):
            bmp = ctypes.c_void_p()
            self._ok(self.g.GdipCreateBitmapFromScan0(self.w, self.h, (self.w * 3 + 3) & ~3, 0x21808, self.px, ctypes.byref(bmp)))
            self._ok(self.g.GdipDrawImageRect(gr, bmp, (w - dw) * lado, (h - dh) / 2, dw + 1, dh + 1))
            self.g.GdipDisposeImage(bmp)
            p = self._pincel(BG, escuro)
            self.g.GdipFillRectangle(gr, p, -1, -1, w + 2, h + 2)
            self.g.GdipDeleteBrush(p)
        return self._tela(w, h, desenhar)

    def com_vidro(self, base, w, h, paineis, alfa):
        """Os cartões de vidro por cima do fundo. Devolve a imagem no formato que o Tk lê (PPM)."""
        def desenhar(gr):
            p = self._pincel(GLASS, alfa)
            for x1, y1, x2, y2, r in paineis:
                c, d = ctypes.c_void_p(), 2 * r
                self.g.GdipCreatePath(0, ctypes.byref(c))
                for x, y, a in ((x1, y1, 180), (x2 - d, y1, 270), (x2 - d, y2 - d, 0), (x1, y2 - d, 90)):
                    self.g.GdipAddPathArc(c, x, y, d, d, a, 90)
                self.g.GdipClosePathFigure(c)
                self.g.GdipFillPath(gr, p, c)
                self.g.GdipDeletePath(c)
            self.g.GdipDeleteBrush(p)
        px, passo = self._tela(w, h, desenhar, base), (w * 3 + 3) & ~3
        if passo != w * 3:
            px = b"".join(px[y * passo:y * passo + w * 3] for y in range(h))
        rgb = bytearray(px)
        rgb[0::3], rgb[2::3] = px[2::3], px[0::3]
        return b"P6 %d %d 255\n" % (w, h) + bytes(rgb)


def ler_arte():
    if ARTE_B64 is not None:
        return base64.b64decode(ARTE_B64)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fundo_theus.jpg"), "rb") as f:
        return f.read()


class Cores(tk.Canvas):
    """Bolinhas de cor, uma marcada, e o "+" pra qualquer outra. Mouse, ou setas com o foco nele."""

    def __init__(self, master, atual, command, outra):
        self.d, self.vao = S(26), S(12)
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, bd=0, height=S(36), takefocus=1, cursor="hand2")
        self.atual, self.command, self.outra, self.has_focus = atual, command, outra, False
        self.total = (len(TEMA_CORES) + 1) * (self.d + self.vao)
        for ev, fn in (("<Button-1>", self._click), ("<Configure>", lambda e: self._draw()),
                       ("<Left>", lambda e: self._andar(-1)), ("<Right>", lambda e: self._andar(1)),
                       ("<Return>", lambda e: self.outra()), ("<FocusIn>", lambda e: self._foco(True)),
                       ("<FocusOut>", lambda e: self._foco(False))):
            self.bind(ev, fn)

    def _foco(self, on):
        self.has_focus = on
        self._draw()

    def _click(self, e):
        i = int(e.x // (self.d + self.vao))
        if i < len(TEMA_CORES):
            self.command(TEMA_CORES[i])
        elif i == len(TEMA_CORES):
            self.outra()

    def _andar(self, passo):
        i = TEMA_CORES.index(self.atual) if self.atual in TEMA_CORES else -1 if passo > 0 else 0
        self.command(TEMA_CORES[(i + passo) % len(TEMA_CORES)])

    def _draw(self):
        self.delete("all")
        backdrop(self)
        meio, x = self.winfo_height() / 2, S(5)
        for cor in (*TEMA_CORES, None):
            propria = cor is None and self.atual not in TEMA_CORES
            y = meio - self.d / 2
            if cor == self.atual or propria:
                a = S(4)
                self.create_oval(x - a, y - a, x + self.d + a, y + self.d + a, outline=TEXT, width=S(2 if self.has_focus else 1.4))
            self.create_oval(x, y, x + self.d, y + self.d, fill=cor or (tema_cores(self.atual)[0] if propria else FIELD),
                             outline="" if cor else MUTED)
            if cor is None:
                q, c = S(5), x + self.d / 2
                tinta = tema_cores(self.atual)[3] if propria else TEXT
                self.create_line(c - q, meio, c + q, meio, fill=tinta, width=S(1.6))
                self.create_line(c, meio - q, c, meio + q, fill=tinta, width=S(1.6))
            x += self.d + self.vao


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
        self.t_sub = T(SUB, MUTED, F_BODY, wrap=True)
        self.t_warn = T("Contra os Termos do Discord: use por sua conta e risco.", FAINT, F_SMALL, "sw")
        self.t_credit = T(f"feito por Samufado   v{APP_VERSION}", ACCENT_HOVER, F_SMALL_B, "se")

        # ----- abas -----
        g = "g_app"
        self.tabs = []
        self.suave = MUTED
        for key, nome in (("main", "Início"), ("ins", "Insígnias"), ("ativ", "Atividade"), ("tema", "Personalizar"), ("perfil", "Perfil")):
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
        self.orbs_tit = T("Quantos orbs mandar", TEXT, F_LABEL, group=g)
        self.orbs_campo = Field(sky)
        self.orbs_var = tk.StringVar(self, "1")
        self.orbs_campo.entry.config(textvariable=self.orbs_var, disabledbackground=FIELD, disabledforeground=MUTED)
        self.orbs_var.trace_add("write", lambda *_: self._orbs_mudou())
        self.w_orbs = self._float(self.orbs_campo, g)
        self.orbs_enviar = 0                    # a quantidade que a pessoa confirmou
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

        # ----- atividade no perfil -----
        g = "g_ativ"
        self.ativ, self.at_dados = None, ativ_ler()
        self.at_luz = sky.create_oval(0, 0, 0, 0, outline="", fill=FAINT, tags=("ui", g))
        self.at_estado = T(ATIV_ESTADOS["parada"][0], TEXT, F_H2, group=g)
        self.at_msg = T(ATIV_DICA, MUTED, F_SMALL, wrap=True, group=g)
        self.at_tit = T("Sua atividade", TEXT, F_LABEL, group=g)
        self.at_tipo = Escolha(sky, ATIV_TIPOS, self.at_dados["tipo"], lambda v: True)
        self.w_at_tipo = self._float(self.at_tipo, g)
        self.at_t_tit = T("Tempo", TEXT, F_LABEL, group=g)
        self.at_tempo = Escolha(sky, ATIV_TEMPOS, self.at_dados["tempo"], lambda v: self._relayout() or True)
        self.w_at_tempo = self._float(self.at_tempo, g)
        self._at_passos = False                      # True: mostra o passo a passo mesmo já tendo ID (o ID não serviu)
        self.at_campo = {}
        for k, dica in ATIV_CAMPOS.items():
            c = Field(sky, placeholder=dica)
            c.set(self.at_dados[k])
            c.entry.bind("<Return>", lambda e: self._ativ_mostrar())
            self.at_campo[k] = c, self._float(c, g)
        self._at_enviando = False
        self.at_foto = Button(sky, "Escolher foto do PC", self._ativ_foto, "ghost")
        self.w_at_foto = self._float(self.at_foto, g)
        self.at_sem = Button(sky, "Tirar foto", self._ativ_sem_foto, "ghost")
        self.w_at_sem = self._float(self.at_sem, g)
        self.at_f_txt = T(ATIV_FOTO, MUTED, F_SMALL, wrap=True, group=g)
        self.at_btn = Button(sky, "Mostrar no perfil", self._ativ_mostrar)
        self.w_at_btn = self._float(self.at_btn, g)
        self.at_parar = Button(sky, "Parar", self._ativ_parar, "ghost")
        self.w_at_parar = self._float(self.at_parar, g)
        self.at_p_tit = T("Primeira vez", TEXT, F_LABEL, group=g)
        self.at_p_txt = T(ATIV_PASSOS, MUTED, F_BODY, wrap=True, group=g)
        self.at_site = Button(sky, "Abrir o site do Discord", lambda: webbrowser.open(ATIV_SITE), "ghost")
        self.w_at_site = self._float(self.at_site, g)
        self._ativ_fase("parada", ATIV_DICA)

        # ----- personalizar -----
        g = "g_tema"
        self.tema = dict(TEMA_PADRAO)
        self.tm_tit = {k: T(nome, TEXT, F_LABEL, group=g) for k, nome in (("cor", "Cor do app"), ("fundo", "Fundo"), ("efeito", "Efeitos"), ("frase", "Frase do topo"))}
        self.tm_cores = Cores(sky, ACCENT, lambda c: self._tema_por(cor=c), self._tema_outra_cor)
        self.w_tm_cores = self._float(self.tm_cores, g)
        self.tm_cor_nota = T("O painel dentro do Discord usa a mesma cor.", MUTED, F_SMALL, wrap=True, group=g)
        self.tm = {}
        for k, (nome, itens) in TEMA_OPCOES.items():
            e = Escolha(sky, itens, TEMA_PADRAO[k], lambda v, k=k: self._tema_escolha(k, v))
            self.tm[k] = (T(nome, MUTED, F_BODY, group=g), e, self._float(e, g))
        self.tm["fundo"][1].bind("<Button-1>", self._tema_clique_fundo)
        self.tm_frase = Field(sky, placeholder=SUB)
        self.w_tm_frase = self._float(self.tm_frase, g)
        self.tm_frase.entry.bind("<KeyRelease>", lambda e: self._tema_frase())
        self.tm_msg = T("Tudo muda na hora e fica salvo neste PC.", MUTED, F_SMALL, wrap=True, group=g)
        self.tm_btn = Button(sky, "Voltar ao visual normal", lambda: self._tema_por(**TEMA_PADRAO), "ghost")
        self.w_tm_btn = self._float(self.tm_btn, g)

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
        visible = {"key": {"g_key"}, "main": {"g_app", "g_main"}, "ins": {"g_app", "g_ins"}, "tema": {"g_app", "g_tema"},
                   "ativ": {"g_app", "g_ativ"},
                   "perfil": {"g_app", "g_perf"}}[screen]
        for grp in sorted(("g_key", "g_app", "g_main", "g_ins", "g_ativ", "g_tema", "g_perf"), key=lambda g: g in visible):
            self.sky.itemconfig(grp, state="normal" if grp in visible else "hidden")    # os visíveis por último: tem item em dois
        for key, tab in self.tabs:
            tab._base = TEXT if key == screen else self.suave     # a cor que volta quando o mouse sai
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
        elif self.screen == "ativ":
            p, vao, alto = S(16), S(10), S(46)
            top = y
            y = self.at_estado.place(ix + S(22), top + p)
            meio = (top + p + y) / 2
            sky.coords(self.at_luz, ix, meio - S(5), ix + S(10), meio + S(5))
            y = cartao(top, self.at_msg.place(ix, y + S(4), iw) + p)
            top = y
            win(self.w_at_tipo, ix + iw - self.at_tipo.total, top + p - S(4), self.at_tipo.total, S(28))
            y = self.at_tit.place(ix, top + p) + S(12)
            win(self.at_campo["nome"][1], ix, y, iw, alto)
            y += alto + vao
            meia, m2 = (iw + S(8) - vao) // 2, (iw - vao) // 2

            def dupla(a, b, yy):
                win(self.at_campo[a][1], ix, yy, m2, alto)
                win(self.at_campo[b][1], ix + m2 + vao, yy, m2, alto)
                return yy + alto + vao
            y = dupla("linha1", "linha2", y)
            self.at_t_tit.place(ix, y + S(4))
            win(self.w_at_tempo, ix + iw - self.at_tempo.total, y, self.at_tempo.total, S(28))
            y += S(28) + vao
            livre = self.at_tempo.atual == "escolher"
            for k in ("comeco", "fim"):
                sky.itemconfig(self.at_campo[k][1], state="normal" if livre else "hidden")
            if livre:
                y = dupla("comeco", "fim", y)
            win(self.w_at_foto, ix - S(4), y, meia, S(48))
            win(self.w_at_sem, ix - S(4) + meia + vao, y, meia, S(48))
            y = self.at_f_txt.place(ix, y + S(48) + S(4), iw) + vao
            win(self.w_at_btn, ix - S(4), y, meia, S(48))
            win(self.w_at_parar, ix - S(4) + meia + vao, y, meia, S(48))
            y = cartao(top, y + S(48) + p - S(4))
            top = y
            tem_id = re.fullmatch(r"\d{17,20}", self.at_dados["id"]) and not self._at_passos
            self.at_p_tit.config(text="Seu aplicativo" if tem_id else "Primeira vez")
            self.at_p_txt.config(text=ATIV_ICONE if tem_id else ATIV_PASSOS)
            y = self.at_p_txt.place(ix, self.at_p_tit.place(ix, top + p) + S(4), iw) + S(12)
            if tem_id:
                win(self.at_campo["id"][1], ix, y, m2, alto)
                win(self.w_at_site, ix + m2 + vao - S(4), y - S(1), m2 + S(8), S(48))
            else:
                win(self.at_campo["id"][1], ix, y, iw, alto)
                y += alto + vao
                win(self.w_at_site, ix - S(4), y, iw + S(8), S(48))
            cartao(top, y + S(48) + p - S(4))
        elif self.screen == "tema":
            p = S(16)
            top = y
            y = self.tm_tit["cor"].place(ix, top + p) + S(8)
            win(self.w_tm_cores, ix - S(1), y, self.tm_cores.total, S(36))
            y = cartao(top, self.tm_cor_nota.place(ix, y + S(36) + S(6), iw) + p)

            def linhas(titulo, chaves, topo):
                yy = self.tm_tit[titulo].place(ix, topo + p) + S(8)
                for k in chaves:
                    nome, e, item = self.tm[k]
                    nome.place(ix, yy + S(5))
                    win(item, ix + iw - e.total, yy, e.total, S(28))
                    yy += S(28) + S(10)
                return cartao(topo, yy - S(10) + p)
            y = linhas("fundo", ("fundo", "luz", "lado"), y)
            y = linhas("efeito", ("vidro", "efeito"), y)
            top = y
            y = self.tm_tit["frase"].place(ix, top + p) + S(8)
            win(self.w_tm_frase, ix, y, iw, S(46))
            y = cartao(top, y + S(46) + p)
            win(self.w_tm_btn, px - S(4), y - S(4), cw + S(8), S(48))
            self.tm_msg.place(px, y + S(48), cw)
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
            orbs = self.ins_modo.atual == "orbs"
            for item in (self.orbs_tit.id, self.w_orbs):
                sky.itemconfig(item, state="normal" if orbs else "hidden")
            if orbs:
                self.orbs_tit.place(ix, y + S(13))
                win(self.w_orbs, ix + iw - S(150), y, S(150), S(46))
                y += S(46) + S(10)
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
        return self.ins_modo.atual != "orbs" and bool(self.ins_feitos.get("min" if self.ins_modo.atual == "tempo" else "ids"))

    def _ins_trocar(self, modo):
        if self.ins_fase in INS_ATIVAS:
            return False
        self.ins_modo.atual = modo
        self.ins_texto.config(text=INS_TEXTO[modo])
        orbs = modo == "orbs"
        self.ins_c_title.config(text="Os orbs não voltam" if orbs else "Ative isto no Discord primeiro")
        self.ins_c_text.config(text=ORBS_CONFIG if orbs else INS_CONFIG)
        self.ins_a_text.config(text=ORBS_ANTES if orbs else INS_ANTES)
        for t, a in zip(self.ins_avisos, ORBS_AVISOS if orbs else INS_AVISOS):
            t.config(text=a)
        self.ins_parte = 0.0
        feitos = len(self.ins_feitos.get("ids", ()))
        self._ins_mostrar("parado", "Escolha o Discord e quantos orbs mandar." if orbs else INS_DICA, feitos, 100)
        return True

    def _ins_clique(self):
        if self.ins_fase in INS_ATIVAS:
            if self.auto is not None:
                self.auto.parar_insignias()
            if self.ins_modo.atual == "orbs":
                self._ins_mostrar("parado", "Parado. Se já tinha enviado, os orbs foram gastos: confira no Discord.")
                return
            self._ins_mostrar("parado", "Parado. Clique em Continuar pra seguir de onde estava." if self._ins_tem()
                              else INS_DICA)
        elif self.ins_modo.atual == "orbs":
            n = ler_orbs(self.orbs_campo.get())
            if n is None:
                self._ins_diz("Escreva quantos orbs mandar: um número inteiro, de 1 pra cima.", YELLOW)
                return

            def enviar():
                self.orbs_enviar = n            # vale o número que estava na pergunta
                self._com_discord(self._ins_ligar)
            self._perguntar(f"Gastar {orbs_texto(n)}?", f"{'Sai' if n == 1 else 'Saem'} da conta que estiver aberta no Discord e não "
                            f"{'volta' if n == 1 else 'voltam'}. Usar script é contra os Termos do Discord (risco de ban).",
                            f"Gastar {orbs_texto(n)}", enviar)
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
        if self.ins_fase == "fim" and self.ins_modo.atual == "variedade":
            self.ins_feitos = {**self.ins_feitos, "ids": []}            # terminou os 100: começa outra leva
        auto, novo = self._auto_pegar()
        self._ins_mostrar("abrindo" if novo else "procurando", "Pode levar alguns segundos.")
        auto.ligar_insignias(js, {**self.ins_feitos, "modo": self.ins_modo.atual, "qtd": self.orbs_enviar})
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
        if self.ins_modo.atual == "orbs":
            if e["fase"] == "fim":
                texto = (f"O Discord aceitou: {orbs_texto(self.orbs_enviar)} pro Void. Se a insígnia Vazio não aparecer no "
                         "seu perfil, espere um pouco ou tente deixar o Discord em inglês.")
        elif e["fase"] == "rodando" and tempo_de_jogo:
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
        orbs = self.ins_modo.atual == "orbs"
        self.ins_estado.config(text="Enviando" if orbs and fase == "rodando" else nome)
        self.sky.itemconfig(self.ins_luz, fill=cor)
        self.ins_modo.set_enabled(fase not in INS_ATIVAS)
        if self.ins_modo.atual == "tempo":
            m = self.ins_feitos.get("min", 0)
            self.ins_conta.config(text=f"{m // 60}h{m % 60:02d}")
            self.ins_parte = 0.0
        elif orbs:
            n = self.orbs_enviar if fase in INS_ATIVAS else ler_orbs(self.orbs_campo.get())
            self.ins_conta.config(text=orbs_texto(n) if n else "")
            self.ins_parte = 0.0
        elif total:
            self.ins_conta.config(text=f"{feitos} de {total}")
            self.ins_parte = feitos / total
        ativa = fase in INS_ATIVAS
        rotulo = "Parar" if ativa else "Continuar" if self._ins_tem() and fase != "fim" else self._orbs_rotulo() if orbs else "Começar"
        self.orbs_campo.entry.config(state="disabled" if ativa else "normal")
        if self.ins_btn.text != rotulo:
            self.ins_btn.set_label(rotulo, "ghost" if ativa else "primary")
        self._ins_diz(texto, YELLOW if fase == "erro" else GREEN if fase == "fim" else MUTED)

    def _orbs_rotulo(self):
        n = ler_orbs(self.orbs_campo.get())
        return f"Enviar {orbs_texto(n)}" if n else "Enviar orbs"

    def _orbs_mudou(self):
        """A pessoa mexeu na quantidade: o botão e o canto mostram o número novo."""
        if self.ins_modo.atual != "orbs" or self.ins_fase in INS_ATIVAS:
            return
        n = ler_orbs(self.orbs_campo.get())
        self.ins_conta.config(text=orbs_texto(n) if n else "")
        self.ins_btn.set_label(self._orbs_rotulo())
        if n and self.ins_fase == "parado":
            self._ins_diz("Escolha o Discord e quantos orbs mandar.")      # tira o aviso de número errado
        self._relayout()

    def _ins_diz(self, texto, cor=MUTED):
        self.ins_msg.config(text=texto, fg=cor)
        self._relayout()

    # ---------- atividade no perfil ----------
    def _ativ_fase(self, fase, texto, cor=MUTED):
        nome, luz = ATIV_ESTADOS[fase]
        self.at_estado.config(text=nome)
        self.sky.itemconfig(self.at_luz, fill=luz)
        self.at_msg.config(text=texto, fg=self.suave if cor == MUTED else cor)
        self.at_btn.set_label("Mostrar no perfil" if self.ativ is None else "Atualizar")
        self.at_parar.set_enabled(self.ativ is not None)
        self._ativ_ver_foto()
        self._relayout()

    def _ativ_mostrar(self):
        d, erro = ativ_arrumar({**self.at_dados, **{k: c.get() for k, (c, _w) in self.at_campo.items()}, "tipo": self.at_tipo.atual,
                                "tempo": self.at_tempo.atual})
        if erro:
            self.at_msg.config(text=erro, fg=YELLOW)
            return self._relayout()
        self.at_dados, self._at_passos = {**d, "ligada": True}, False
        for k, (c, _w) in self.at_campo.items():
            c.set(d[k])
        self._ativ_salvar()
        self._ativ_ligar()

    def _ativ_ver_foto(self):
        tem, livre = bool(self.at_dados["imagem"]), not self._at_enviando
        self.at_foto.set_label("Enviando…" if not livre else "Trocar foto" if tem else "Escolher foto do PC", enabled=livre)
        self.at_sem.set_enabled(tem and livre)
        self.at_f_txt.config(text="Foto pronta." if tem else ATIV_FOTO, fg=self.suave)

    def _ativ_foto(self):
        from tkinter import filedialog
        self._guardando = True                       # não se atualiza com a janela de escolher aberta
        try:
            arq = filedialog.askopenfilename(parent=self, title="Escolha a foto da atividade",
                                             filetypes=[("Imagens", "*.jpg *.jpeg *.png *.bmp *.gif")])
        finally:
            self._guardando = False
        if not arq:
            return
        try:
            if os.path.getsize(arq) > 40 * 1024 * 1024:
                raise ValueError("maior que 40 MB")
            with open(arq, "rb") as f:
                jpg = Foto(f.read()).jpg(512)
        except (OSError, ValueError) as e:
            log_fv(f"Foto da atividade: {e}")
            self.at_f_txt.config(text="Não consegui abrir essa foto. Tente JPG ou PNG, de até 40 MB.", fg=YELLOW)
            return self._relayout()
        self._ativ_mandar_foto(jpg)

    def _ativ_sem_foto(self):
        self._ativ_mandar_foto(b"")

    def _ativ_mandar_foto(self, jpg):
        self._at_enviando = True
        self._ativ_ver_foto()

        def work():
            try:
                r = ativ_enviar_foto(jpg), None
            except ValueError as e:
                r = None, str(e)
            except Exception as e:
                log_fv(f"Foto da atividade: {type(e).__name__}: {e}")
                r = None, "Sem conexão com o site. Confira a internet e tente de novo."
            self.events.put(("ativ_foto", r))
        threading.Thread(target=work, daemon=True).start()

    def _ativ_foto_foi(self, link, erro):
        self._at_enviando = False
        if erro is None:
            self.at_dados = {**self.at_dados, "imagem": link}
            self._ativ_salvar()
            if self.ativ is not None:                # já está no perfil: troca na hora
                self._ativ_ligar()
        self._ativ_ver_foto()
        if erro:
            self.at_f_txt.config(text=erro, fg=YELLOW)
        self._relayout()

    def _ativ_salvar(self):
        try:
            ativ_gravar(self.at_dados)
        except OSError as e:
            log_fv(f"Atividade: não deu pra salvar ({e}).")

    def _ativ_ligar(self):
        if self.ativ is not None:
            self.ativ.trocar(self.at_dados)
            return
        self.ativ = Atividade(self.at_dados, lambda *x: self.events.put(("ativ", x)))
        self.ativ.start()
        self._ativ_fase("abrindo", "Falando com o Discord…")

    def _ativ_parar(self, lembrar=True):
        """lembrar=False: só para agora (fechando o app ou sem key); na próxima vez ela volta sozinha."""
        if lembrar:
            self.at_dados["ligada"] = False
            self._ativ_salvar()
        if self.ativ is not None:
            self.ativ.parar()
            self.ativ = None
            self._ativ_fase("parada", ATIV_DICA)

    def _ativ_voltar(self):
        """Ao abrir o app: se estava no perfil quando fechou, volta."""
        if Licenca.atual is not None and self.ativ is None and self.at_dados["ligada"] and ativ_arrumar(self.at_dados)[1] is None:
            self._ativ_ligar()

    def _ativ_evento(self, quem, fase, texto):
        if quem is not self.ativ:                    # aviso atrasado de uma que já foi parada
            return
        if fase == "erro":
            self._at_passos = True
            self._ativ_parar()
            self._ativ_fase("parada", texto, YELLOW)
        elif fase != "parada":
            self._ativ_fase(fase, texto)

    # ---------- personalizar ----------
    def _tema_abrir(self):
        """Ao abrir o app: põe o tema salvo."""
        self.tema = tema_ler()
        self.tm_frase.set(self.tema["frase"])
        try:
            self._tema_aplicar()
        except Exception as e:                       # foto apagada ou estragada: não pode travar a abertura
            log_fv(f"Tema: {type(e).__name__}: {e}")
            self.tema["fundo"] = "espaco"
            self._tema_aplicar()

    def _tema_aplicar(self):
        global ACCENT, ACCENT_HOVER, ACCENT_DIM, ACCENT_FG
        t, sky, foto = self.tema, self.sky, None
        if t["fundo"] != "espaco":
            chave = t["fundo"]
            if chave == "foto":
                with open(TEMA_FOTO, "rb") as f:
                    dados = f.read()
            else:
                dados = ler_arte()
            if getattr(self, "_tema_foto", (None,))[0] != (chave, len(dados), hash(dados)):
                self._tema_foto = (chave, len(dados), hash(dados)), Foto(dados)
            foto = self._tema_foto[1], TEMA_LADO[t["lado"]], TEMA_LUZ[t["luz"]]
        ACCENT, ACCENT_HOVER, ACCENT_DIM, ACCENT_FG = tema_cores(t["cor"])
        Button.STYLES["primary"].update(fill=ACCENT, hover=ACCENT_HOVER, outline=ACCENT, fg=ACCENT_FG)
        for item, cor in ((self.t_credit.id, ACCENT_HOVER), (self.ins_c_title.id, ACCENT_HOVER), (self.tab_line, ACCENT),
                          (self.ins_barra, ACCENT)):
            sky.itemconfig(item, fill=cor)
        for campo in (self.key_field, self.tm_frase, *(c for c, _w in self.at_campo.values())):
            campo.entry.config(selectbackground=ACCENT_DIM)
        blobs = StarField.BLOBS
        if ACCENT.lower() != TEMA_PADRAO["cor"]:
            blobs = tuple((*b[:3], tuple(int(v * k) for v in hex_rgb(ACCENT))) for b, k in zip(blobs, (0.13, 0.05)))
        self.suave = SUAVE if foto else MUTED
        self.t_sub.config(text=t["frase"] or SUB, fg=self.suave)
        self.t_warn.config(fg=self.suave if foto else FAINT)
        for key, tab in self.tabs:
            tab._base = TEXT if key == self.screen else self.suave
            tab.config(fg=tab._base)
        for nome, _e, _item in self.tm.values():
            nome.config(fg=self.suave)
        for ct in (self.at_p_txt, self.at_f_txt):
            ct.config(fg=self.suave)
        rosa = ACCENT.lower() == TEMA_PADRAO["cor"]
        for ct, texto in ((self.opcoes[0][1], OPCOES[0][1]), (self.d_text, DEPOIS)):
            ct.config(text=texto if rosa else texto.replace("painel rosa", "painel"))
        self.tm_cores.atual = t["cor"].lower()
        for k, (_nome, e, _item) in self.tm.items():
            e.atual = t[k]
        for k in ("luz", "lado"):                    # sem foto, não mudam nada
            self.tm[k][1].set_enabled(foto is not None)
        sky.tema(foto, (TEMA_VIDRO_FOTO if foto else TEMA_VIDRO)[t["vidro"]], t["efeito"], blobs)
        for w in sky.listeners:
            w._draw()
        self._relayout()

    def _tema_por(self, **muda):
        """Muda, mostra na hora e salva. Se der errado, volta como estava."""
        antes = self.tema
        self.tema = {**antes, **muda}
        try:
            self._tema_aplicar()
            tema_gravar(self.tema)
        except Exception as e:
            log_fv(f"Tema: {type(e).__name__}: {e}")
            self.tema = antes
            self._tema_aplicar()
            self._tema_diz("Não deu pra usar isso. Se for uma foto, tente JPG ou PNG.", YELLOW)
            return False
        if "frase" in muda and self.focus_get() is not self.tm_frase.entry:
            self.tm_frase.set(self.tema["frase"])
        self._tema_diz("Salvo.", GREEN)
        return True

    def _tema_diz(self, texto, cor):
        self.tm_msg.config(text=texto, fg=cor)

    def _tema_escolha(self, k, v):
        return self._tema_foto_nova() if (k, v) == ("fundo", "foto") else self._tema_por(**{k: v})

    def _tema_clique_fundo(self, e):
        """Clicar em "Escolher..." com ele já marcado abre a busca de novo."""
        w = self.tm["fundo"][1]
        if self.tema["fundo"] == "foto" and w.total - w.larg[-1] <= e.x < w.total:
            self._tema_foto_nova()
        else:
            w._click(e)

    def _tema_foto_nova(self):
        from tkinter import filedialog
        self._guardando = True                       # não se atualiza com a janela de escolher aberta
        try:
            arq = filedialog.askopenfilename(parent=self, title="Escolha a foto de fundo",
                                             filetypes=[("Imagens", "*.jpg *.jpeg *.png *.bmp *.gif")])
        finally:
            self._guardando = False
        if not arq:
            return False
        try:
            if os.path.getsize(arq) > 40 * 1024 * 1024:
                raise ValueError("maior que 40 MB")
            with open(arq, "rb") as f:
                dados = f.read()
            Foto(dados)                              # só troca a guardada se esta abrir
            os.makedirs(APP_DIR, exist_ok=True)
            with open(TEMA_FOTO, "wb") as f:
                f.write(dados)
        except (OSError, ValueError) as e:
            log_fv(f"Foto: {e}")
            self._tema_diz("Não consegui abrir essa foto. Tente JPG ou PNG, de até 40 MB.", YELLOW)
            return False
        return self._tema_por(fundo="foto")

    def _tema_outra_cor(self):
        from tkinter import colorchooser
        self._guardando = True
        try:
            _rgb, cor = colorchooser.askcolor(self.tema["cor"], parent=self, title="Escolha a cor")
        finally:
            self._guardando = False
        if cor:
            self._tema_por(cor=cor.lower())

    def _tema_frase(self):
        frase = " ".join(self.tm_frase.get().split())[:TEMA_FRASE_MAX]
        if frase == self.tema["frase"]:
            return
        self.tema["frase"] = frase                   # só o texto muda: não refaz o fundo a cada letra
        self.t_sub.config(text=frase or SUB)
        self._relayout()
        try:
            tema_gravar(self.tema)
            self._tema_diz("Salvo.", GREEN)
        except OSError as e:
            self._tema_diz(f"Não deu pra salvar: {e}", YELLOW)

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
        self._tema_abrir()
        self.show("main")
        self._ativ_voltar()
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
            self._ativ_parar(lembrar=False)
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
        self._ativ_parar(lembrar=False)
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
                elif kind == "ativ":
                    self._ativ_evento(*d)
                elif kind == "ativ_foto":
                    self._ativ_foto_foi(*d)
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
