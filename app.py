from flask import Flask, request, jsonify
import os
import swisseph as swe

app = Flask(__name__)

PLANETAS = {
    "Sol": swe.SUN,
    "Lua": swe.MOON,
    "Mercurio": swe.MERCURY,
    "Venus": swe.VENUS,
    "Marte": swe.MARS,
    "Jupiter": swe.JUPITER,
    "Saturno": swe.SATURN,
    "Urano": swe.URANUS,
    "Netuno": swe.NEPTUNE,
    "Plutao": swe.PLUTO,
    "NodoNorte": swe.MEAN_NODE,
}

SIGNOS = [
    "Aries", "Touro", "Gemeos", "Cancer", "Leao", "Virgem",
    "Libra", "Escorpiao", "Sagitario", "Capricornio", "Aquario", "Peixes"
]

# FLG_SPEED faz a Swiss Ephemeris calcular a velocidade do planeta,
# necessária para saber se ele está retrógrado (velocidade negativa).
FLAGS = swe.FLG_MOSEPH | swe.FLG_SPEED


def signo_da_posicao(grau_absoluto):
    indice_signo = int(grau_absoluto // 30)
    grau_no_signo = grau_absoluto % 30
    return SIGNOS[indice_signo], round(grau_no_signo, 2)


def calcular_jd_ut(data, hora, fuso):
    ano, mes, dia = [int(x) for x in data.split("-")]
    h, m = [int(x) for x in hora.split(":")]
    hora_decimal = h + (m / 60.0)
    hora_ut = hora_decimal - fuso
    jd_ut = swe.julday(ano, mes, dia, hora_ut)
    return jd_ut, ano, mes, dia


def planetas_e_casas(jd_ut, lat, lon):
    planetas_resultado = {}
    for nome, codigo in PLANETAS.items():
        posicao, _ = swe.calc_ut(jd_ut, codigo, FLAGS)
        grau_absoluto = posicao[0]
        latitude_eclip = posicao[1]
        velocidade = posicao[3]
        signo, grau_no_signo = signo_da_posicao(grau_absoluto)
        planetas_resultado[nome] = {
            "grau_absoluto": round(grau_absoluto, 2),
            "signo": signo,
            "grau_no_signo": grau_no_signo,
            "retrogrado": velocidade < 0,
            # velocidade em graus por dia (negativa = retrógrado): o site usa para saber quando o planeta está na estação (quase parado)
            "velocidade": round(velocidade, 4),
            "latitude": round(latitude_eclip, 2)
        }

    cusps, ascmc = swe.houses(jd_ut, lat, lon, b'P')
    casas_resultado = {}
    for i, grau_absoluto in enumerate(cusps, start=1):
        signo, grau_no_signo = signo_da_posicao(grau_absoluto)
        casas_resultado[f"Casa{i}"] = {
            "grau_absoluto": round(grau_absoluto, 2),
            "signo": signo,
            "grau_no_signo": grau_no_signo
        }

    ascendente_signo, ascendente_grau = signo_da_posicao(ascmc[0])
    meio_ceu_signo, meio_ceu_grau = signo_da_posicao(ascmc[1])

    return (
        planetas_resultado,
        casas_resultado,
        {"signo": ascendente_signo, "grau": ascendente_grau},
        {"signo": meio_ceu_signo, "grau": meio_ceu_grau}
    )


def longitude_corpo(jd_ut, corpo):
    posicao, _ = swe.calc_ut(jd_ut, corpo, swe.FLG_MOSEPH)
    return posicao[0]


def sizigia_pre_natal(jd_referencia):
    """Encontra a Lua Nova ou Lua Cheia mais recente antes de jd_referencia."""
    RATE = 12.19075  # graus/dia, velocidade média relativa Lua-Sol

    sol_ref = longitude_corpo(jd_referencia, swe.SUN)
    lua_ref = longitude_corpo(jd_referencia, swe.MOON)
    fase = (lua_ref - sol_ref) % 360
    alvo = 0.0 if fase < 180 else 180.0
    tipo = "Lua Nova" if alvo == 0.0 else "Lua Cheia"

    graus_desde_evento = (fase - alvo) % 360
    jd = jd_referencia - (graus_desde_evento / RATE)

    for _ in range(8):
        sol = longitude_corpo(jd, swe.SUN)
        lua = longitude_corpo(jd, swe.MOON)
        diff = (lua - sol) % 360
        erro = ((diff - alvo + 180) % 360) - 180
        jd = jd - (erro / RATE)

    grau_absoluto = longitude_corpo(jd, swe.MOON)
    signo, grau_no_signo = signo_da_posicao(grau_absoluto)

    return {
        "tipo": tipo,
        "grau_absoluto": round(grau_absoluto, 2),
        "signo": signo,
        "grau_no_signo": grau_no_signo,
        "jd_ut": round(jd, 5)
    }


def calcular_mapa_natal(data, hora, lat, lon, fuso):
    jd_ut, ano, mes, dia = calcular_jd_ut(data, hora, fuso)
    planetas_resultado, casas_resultado, ascendente, meio_ceu = planetas_e_casas(jd_ut, lat, lon)
    sizigia = sizigia_pre_natal(jd_ut)

    return {
        "sucesso": True,
        "planetas": planetas_resultado,
        "casas": casas_resultado,
        "ascendente": ascendente,
        "meio_ceu": meio_ceu,
        "sizigia": sizigia
    }


def calcular_revolucao_solar(data_nasc, hora_nasc, lat_nasc, lon_nasc, fuso_nasc,
                              ano_alvo, lat_sr, lon_sr, fuso_sr):
    jd_natal, ano_nasc, mes_nasc, dia_nasc = calcular_jd_ut(data_nasc, hora_nasc, fuso_nasc)
    sol_natal = longitude_corpo(jd_natal, swe.SUN)

    jd_inicio_busca = swe.julday(ano_alvo, mes_nasc, dia_nasc, 0) - 2
    jd_retorno = swe.solcross_ut(sol_natal, jd_inicio_busca, swe.FLG_MOSEPH)
    sizigia = sizigia_pre_natal(jd_retorno)

    planetas_resultado, casas_resultado, ascendente, meio_ceu = planetas_e_casas(jd_retorno, lat_sr, lon_sr)

    ano_r, mes_r, dia_r, hora_ut_decimal = swe.revjul(jd_retorno)
    hora_local_decimal = hora_ut_decimal + fuso_sr
    h_local = int(hora_local_decimal) % 24
    m_local = int(round((hora_local_decimal - int(hora_local_decimal)) * 60))

    return {
        "sucesso": True,
        "momento_exato": {
            "data_utc": f"{ano_r:04d}-{mes_r:02d}-{dia_r:02d}",
            "hora_utc": round(hora_ut_decimal, 4),
            "hora_local": f"{h_local:02d}:{m_local:02d}"
        },
        "planetas": planetas_resultado,
        "casas": casas_resultado,
        "ascendente": ascendente,
        "meio_ceu": meio_ceu,
        "sizigia": sizigia
    }


def calcular_revolucao_lunar(data_nasc, hora_nasc, lat_nasc, lon_nasc, fuso_nasc, data_inicio):
    """Primeiro retorno da Lua ao grau natal a partir de data_inicio (AAAA-MM-DD, 00:00 no fuso de nascimento).

    O mapa do retorno é sempre no local de nascimento.
    """
    jd_natal, _, _, _ = calcular_jd_ut(data_nasc, hora_nasc, fuso_nasc)
    lua_natal = longitude_corpo(jd_natal, swe.MOON)

    jd_inicio_busca, _, _, _ = calcular_jd_ut(data_inicio, "00:00", fuso_nasc)
    jd_retorno = swe.mooncross_ut(lua_natal, jd_inicio_busca, swe.FLG_MOSEPH)
    sizigia = sizigia_pre_natal(jd_retorno)

    planetas_resultado, casas_resultado, ascendente, meio_ceu = planetas_e_casas(jd_retorno, lat_nasc, lon_nasc)

    ano_r, mes_r, dia_r, hora_ut_decimal = swe.revjul(jd_retorno)

    # Data e hora locais (fuso de nascimento), arredondadas ao minuto já com a virada de dia/hora resolvida.
    jd_local_min = round((jd_retorno + fuso_nasc / 24.0) * 1440) / 1440
    ano_l, mes_l, dia_l, hora_local_decimal = swe.revjul(jd_local_min)
    total_min = int(round(hora_local_decimal * 60))
    h_local, m_local = divmod(total_min, 60)

    return {
        "sucesso": True,
        "momento_exato": {
            "data_utc": f"{ano_r:04d}-{mes_r:02d}-{dia_r:02d}",
            "hora_utc": round(hora_ut_decimal, 4),
            "data_local": f"{ano_l:04d}-{mes_l:02d}-{dia_l:02d}",
            "hora_local": f"{h_local:02d}:{m_local:02d}",
            "jd_ut": round(jd_retorno, 5)
        },
        "planetas": planetas_resultado,
        "casas": casas_resultado,
        "ascendente": ascendente,
        "meio_ceu": meio_ceu,
        "sizigia": sizigia
    }


@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return response


@app.route('/api/index', methods=['GET', 'OPTIONS'])
def index():
    if request.method == 'OPTIONS':
        return '', 204
    try:
        data = request.args.get('data', '')
        hora = request.args.get('hora', '')
        lat = float(request.args.get('lat', '0'))
        lon = float(request.args.get('lon', '0'))
        fuso = float(request.args.get('fuso', '0'))

        resultado = calcular_mapa_natal(data, hora, lat, lon, fuso)
        return jsonify(resultado), 200
    except Exception as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 400


@app.route('/api/revolucao', methods=['GET', 'OPTIONS'])
def revolucao():
    if request.method == 'OPTIONS':
        return '', 204
    try:
        data = request.args.get('data', '')
        hora = request.args.get('hora', '')
        lat = float(request.args.get('lat', '0'))
        lon = float(request.args.get('lon', '0'))
        fuso = float(request.args.get('fuso', '0'))
        ano = int(request.args.get('ano', '0'))

        lat_sr = float(request.args.get('lat_sr', lat))
        lon_sr = float(request.args.get('lon_sr', lon))
        fuso_sr = float(request.args.get('fuso_sr', fuso))

        resultado = calcular_revolucao_solar(
            data, hora, lat, lon, fuso, ano, lat_sr, lon_sr, fuso_sr
        )
        return jsonify(resultado), 200
    except Exception as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 400


@app.route('/api/revolucao_lunar', methods=['GET', 'OPTIONS'])
def revolucao_lunar():
    if request.method == 'OPTIONS':
        return '', 204
    try:
        data = request.args.get('data', '')
        hora = request.args.get('hora', '')
        lat = float(request.args.get('lat', '0'))
        lon = float(request.args.get('lon', '0'))
        fuso = float(request.args.get('fuso', '0'))
        data_inicio = request.args.get('data_inicio', '')

        resultado = calcular_revolucao_lunar(data, hora, lat, lon, fuso, data_inicio)
        return jsonify(resultado), 200
    except Exception as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 400


# ---------------------------------------------------------------
# Estrelas fixas (rota nova, não mexe em nada do resto)
# O catálogo da Swiss Ephemeris (sefstars.txt) fica na pasta ephe/.
# A busca é pela designação de Bayer (", alVir"), que não muda de grafia.
# ---------------------------------------------------------------
PASTA_EPHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ephe")

# (nome em português / descrição, nome tradicional, designação no catálogo)
ESTRELAS_FIXAS = [
    ("Espiga", "Spica", "alVir"),
    ("Lira", "Vega", "alLyr"),
    ("Boca do Peixe Austral", "Fomalhaut", "alPsA"),
    ("Cisne", "Deneb", "alCyg"),
    ("Coroa Boreal", "Alphecca", "alCrB"),
    ("Coração do Leão", "Regulus", "alLeo"),
    ("Arcturo", "Arcturus", "alBoo"),
    ("Águia", "Altair", "alAql"),
    ("Antares", "Antares", "alSco"),
    ("Extremidade da perna esquerda de Órion", "Rigel", "beOri"),
    ("Meio do cinturão de Órion", "Alnilam", "epOri"),
    ("Ombro direito do Auriga", "Menkalinan", "beAur"),
    ("Joelho de Sagitário", "Rukbat", "alSgr"),
    ("Górgona de Perseu", "Algol", "bePer"),
    ("Cão", "Sirius", "alCMa"),
    ("Cabeça do gêmeo seguinte", "Pollux", "beGem"),
    ("Garra boreal do Escorpião", "Zubeneschamali", "beLib"),
    ("Cabeça do gêmeo anterior", "Castor", "alGem"),
    ("Ombro dianteiro de Órion", "Bellatrix", "gaOri"),
    ("Procyon", "Procyon", "alCMi"),
    ("Ombro direito de Órion", "Betelgeuse", "alOri"),
    ("Estrela comum do Cavalo e de Andrômeda", "Alpheratz", "alAnd"),
    ("Pé direito do Centauro", "Rigil Kentaurus", "alCen"),
    ("Última do Rio", "Acamar", "th-1Eri"),
    ("Cauda do Leão", "Denebola", "beLeo"),
    ("Quadris do Leão", "Zosma", "deLeo"),
    ("Hidra", "Alphard", "alHya"),
    ("Híades", "Aldebaran", "alTau"),
]


def calcular_estrelas_fixas(data, hora, fuso):
    swe.set_ephe_path(PASTA_EPHE)
    jd_ut, _, _, _ = calcular_jd_ut(data, hora or "12:00", fuso)
    resultado = {}
    for descricao, nome, bayer in ESTRELAS_FIXAS:
        posicao, _, _ = swe.fixstar_ut("," + bayer, jd_ut, swe.FLG_MOSEPH)
        signo, grau_no_signo = signo_da_posicao(posicao[0])
        resultado[nome] = {
            "descricao": descricao,
            "grau_absoluto": round(posicao[0], 4),
            "signo": signo,
            "grau_no_signo": round(grau_no_signo, 4),
            "latitude": round(posicao[1], 4),
        }
    return {"sucesso": True, "jd_ut": round(jd_ut, 5), "estrelas": resultado}


@app.route('/api/estrelas', methods=['GET', 'OPTIONS'])
def estrelas():
    if request.method == 'OPTIONS':
        return '', 204
    try:
        data = request.args.get('data', '')
        hora = request.args.get('hora', '')
        fuso = float(request.args.get('fuso', '0'))
        return jsonify(calcular_estrelas_fixas(data, hora, fuso)), 200
    except Exception as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 400
