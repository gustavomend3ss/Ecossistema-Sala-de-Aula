"""Roda os cenários W01 a W16 da plataforma web e mostra a saída obtida de cada um.

Uso, na pasta backend, com o ambiente virtual ativo:

    python evidencias_web.py

Usa um banco SQLite temporário com os dados fictícios, então não altera o
banco de desenvolvimento. Cada cenário chama a API como o aplicativo faria e
imprime o código de status e o trecho da resposta que importa. A saída também
é gravada em evidencias_web.txt. Os cenários do assistente e do motor de
regras ficam em evidencias.py.
"""

import json
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/evidencias.db"
os.environ["GEMINI_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app import seed, seguranca  # noqa: E402
from app import seguranca as _seg  # noqa: E402
from app.main import app  # noqa: E402
from app.servicos import gemini, sintese  # noqa: E402

linhas = []


def br(v, casas=1):
    return "não avaliável" if v is None else f"{v:.{casas}f}".replace(".", ",")


def registrar(caso, entrada, obtida):
    linhas.append((caso, entrada, obtida))
    print(f"{caso:4} | {entrada}\n     -> {obtida}\n")


def novo_cliente():
    seed.carregar()
    seguranca._falhas.clear()
    sintese.chamador_padrao = None
    gemini.chamador_padrao = None
    return TestClient(app)


def entrar(c, login):
    return {"Authorization": "Bearer " + c.post("/sessoes", json={"login": login, "senha": "demo123"}).json()["token"]}


def mid(c, cab, turma, codigo):
    t = c.get(f"/turmas/{turma}", headers=cab).json()
    return next(e["matricula_id"] for e in t["estudantes"] if e["codigo"] == codigo)


def perguntar(c, cab, pergunta, conversa=None):
    corpo = {"pergunta": pergunta}
    if conversa:
        corpo["conversa_id"] = conversa
    return c.post("/assistente/mensagens", headers=cab, json=corpo).json()


# ------------------------------------------------------------- W01 a W16

c = novo_cliente()
r = c.post("/sessoes", json={"login": "prof.gabriel", "senha": "errada"})
registrar("W01", "Login de prof.gabriel com senha errada", f"HTTP {r.status_code}: \"{r.json()['detail']}\"")

r = c.get("/turmas")
registrar("W02", "GET /turmas sem token", f"HTTP {r.status_code}: \"{r.json()['detail']}\"")

ana = entrar(c, "ana.lima")
token = ana["Authorization"].split()[1]
_carga, assinatura = token.split(".")
falsa = _seg._b64(json.dumps({"uid": 1, "exp": 9999999999, "n": "x"}).encode())
r1 = c.get("/turmas", headers={"Authorization": f"Bearer {falsa}.{assinatura}"})
_tempo = _seg.time.time
_seg.time.time = lambda: 9_999_999_999
r2 = c.get("/turmas", headers=ana)
_seg.time.time = _tempo
registrar("W03", "Token com a carga trocada; depois, token vencido", f"HTTP {r1.status_code}; HTTP {r2.status_code}")

for _ in range(5):
    c.post("/sessoes", json={"login": "prof.gabriel", "senha": "errada"})
r = c.post("/sessoes", json={"login": "prof.gabriel", "senha": "demo123"})
outro = c.post("/sessoes", json={"login": "ana.lima", "senha": "demo123"}).status_code
registrar("W04", "Cinco senhas erradas e, na sexta tentativa, a senha certa",
          f"HTTP {r.status_code}, Retry-After {r.headers['Retry-After']} s; ana.lima entra normalmente (HTTP {outro})")

c = novo_cliente()
prof = entrar(c, "prof.gabriel")
r = c.get("/turmas", headers=prof)
registrar("W05", "Cabeçalhos de qualquer resposta da API",
          f"X-Content-Type-Options {r.headers['X-Content-Type-Options']}; X-Frame-Options {r.headers['X-Frame-Options']}; "
          f"Cache-Control {r.headers['Cache-Control']}")

ana = entrar(c, "ana.lima")
mid_ana = next(t["matricula_id"] for t in c.get("/turmas", headers=ana).json() if t["codigo"] == "A01")
a02 = mid(c, prof, 1, "A02")
r1 = c.get(f"/matriculas/{a02}/registros", headers=ana)
r2 = c.get("/turmas/3", headers=prof)
registrar("W06", "Ana abre a matrícula do Bruno; prof.gabriel abre a turma de Banco de Dados (da prof.helena)",
          f"HTTP {r1.status_code}: \"{r1.json()['detail']}\"; HTTP {r2.status_code}")

r1 = c.put(f"/matriculas/{mid_ana}/notas/1", headers=ana, json={"valor": 10})
r2 = c.put(f"/matriculas/{mid_ana}/entregas/1", headers=ana, json={"entregue": True})
registrar("W07", "Ana tenta mudar a própria nota e marcar uma entrega", f"HTTP {r1.status_code}; HTTP {r2.status_code}")

regs = c.get(f"/matriculas/{a02}/registros", headers=prof).json()
r = c.put(f"/matriculas/{a02}/notas/{regs['avaliacoes'][0]['avaliacao_id']}", headers=prof, json={"valor": 11})
depois = c.get(f"/matriculas/{a02}/registros", headers=prof).json()
registrar("W08", "PUT de nota 11 numa avaliação de 0 a 10",
          f"HTTP {r.status_code}: \"{r.json()['detail']}\"; nota continua {br(depois['avaliacoes'][0]['valor'])}")

av = c.get(f"/matriculas/{mid_ana}/registros", headers=ana).json()["avaliacoes"]
r = c.post(f"/matriculas/{mid_ana}/conferencias", headers=ana,
           json={"referencia": f"avaliacao:{av[0]['avaliacao_id']}", "mensagem": "Confere a primeira prova?"})
pid = r.json()["id"]
r2 = c.put(f"/conferencias/{pid}", headers=ana,
           json={"referencia": f"avaliacao:{av[1]['avaliacao_id']}", "mensagem": "Era a segunda prova, desculpe."})
carla = entrar(c, "carla.dias")
r3 = c.delete(f"/conferencias/{pid}", headers=carla)
r4 = c.delete(f"/conferencias/{pid}", headers=prof)
r5 = c.delete(f"/conferencias/{pid}", headers=ana)
registrar("W09", "Ana cria, edita e remove um pedido; Carla e o professor tentam removê-lo",
          f"criar HTTP {r.status_code}; editar HTTP {r2.status_code} (\"{r2.json()['referencia_rotulo']}\"); "
          f"Carla HTTP {r3.status_code}; professor HTTP {r4.status_code}; Ana remove HTTP {r5.status_code}")

r = c.post(f"/matriculas/{mid_ana}/conferencias", headers=ana, json={"referencia": "geral", "mensagem": "   oi   "})
registrar("W10", "Pedido com mensagem \"   oi   \" (só 2 letras depois da limpeza)", f"HTTP {r.status_code}")

pid = c.post(f"/matriculas/{mid_ana}/conferencias", headers=ana,
             json={"referencia": "geral", "mensagem": "Pode conferir minhas faltas?"}).json()["id"]
c.post(f"/conferencias/{pid}/resposta", headers=prof, json={"resposta": "Conferido, está certo."})
r = c.put(f"/conferencias/{pid}", headers=ana, json={"referencia": "geral", "mensagem": "Mudei de ideia."})
registrar("W11", "Ana edita um pedido que o professor já respondeu", f"HTTP {r.status_code}: \"{r.json()['detail']}\"")

conv = perguntar(c, prof, "Quem está em risco em Estrutura de Dados?")["conversa_id"]
r = c.get(f"/assistente/conversas/{conv}", headers=entrar(c, "prof.helena"))
registrar("W12", "prof.helena abre a conversa do assistente de prof.gabriel", f"HTTP {r.status_code}")

r = c.post(f"/matriculas/{a02}/analises", headers=prof)
registrar("W13", "Data de criação de uma análise devolvida pela API", f"criado_em = {r.json()['criado_em']}")

r1 = c.post("/turmas/1/atividades", headers=prof, json={"titulo": "  Lista\t3:   lógica  ", "prazo": "2026-12-01"})
r2 = c.post("/turmas/1/atividades", headers=prof, json={"titulo": "ab", "prazo": "2026-12-01"})
r3 = c.post("/turmas/1/atividades", headers=prof, json={"titulo": "Lista 4", "prazo": "31/12/2026"})
r4 = c.post("/turmas/3/atividades", headers=prof, json={"titulo": "Lista 4", "prazo": "2026-12-01"})
registrar("W14", "Atividade com título \"  Lista\\t3:   lógica  \"; título \"ab\"; prazo 31/12/2026; turma alheia",
          f"HTTP {r1.status_code}, título gravado \"{r1.json()['titulo']}\"; HTTP {r2.status_code}; HTTP {r3.status_code}; HTTP {r4.status_code}")

c = novo_cliente()
prof = entrar(c, "prof.gabriel")
mapa = next(x for x in c.get("/turmas/1/atividades", headers=prof).json() if x["titulo"].startswith("Mapa"))
registrar("W15", "Radar da atividade \"Mapa de frames\" na turma de IA", f"contagem {mapa['contagem']}")

a02 = mid(c, prof, 1, "A02")
mapa_id = mapa["id"]
r = c.put(f"/matriculas/{a02}/entregas/{mapa_id}", headers=prof, json={"entregue": True})
mapa2 = next(x for x in c.get("/turmas/1/atividades", headers=prof).json() if x["id"] == mapa_id)
registrar("W16", "Professor marca a entrega do Bruno (A02) no mapa de frames",
          f"HTTP {r.status_code}; contagem passa a {mapa2['contagem']}")

with open("evidencias_web.txt", "w", encoding="utf-8") as f:
    for caso, entrada, obtida in linhas:
        f.write(f"{caso}\t{entrada}\t{obtida}\n")
print(f"{len(linhas)} cenários executados. Resultado gravado em evidencias_web.txt")
