import pandas as pd
import streamlit as st
import plotly.express as px
from io import StringIO

# Configuração da página
st.set_page_config(page_title="Dashboard GEX", layout="wide")
st.title("📈 Dashboard para GEX")

file = st.file_uploader("📁 Faça upload do arquivo CSV", type="csv")

if file: 
    raw = file.getvalue().decode("utf-8")
    lines = raw.splitlines()
    header_index = next((i for i, line in enumerate(lines) if line.startswith("Expiration Date")), None)

    if header_index is None:
        st.error("❌ Cabeçalho 'Expiration Date' não encontrado no CSV.")
        st.text_area("Conteúdo bruto do CSV", raw, height=200)
        st.stop()

    csv_data = "\n".join(lines[header_index:])
    df = pd.read_csv(StringIO(csv_data))

    # Separa calls e puts
    calls = df[["Expiration Date", "Calls", "Strike", "Delta", "Gamma", "Open Interest"]].copy()
    calls["Type"] = "call"
    calls["Ativo"] = calls["Calls"].str.extract(r'([A-Z]{3,5})')
    calls["GEX"] = calls["Open Interest"] * calls["Gamma"] * 100

    puts = df[["Expiration Date", "Puts", "Strike", "Delta.1", "Gamma.1", "Open Interest.1"]].copy()
    puts.columns = ["Expiration Date", "Puts", "Strike", "Delta", "Gamma", "Open Interest"]
    puts["Type"] = "put"
    puts["Ativo"] = puts["Puts"].str.extract(r'([A-Z]{3,5})')
    puts["GEX"] = puts["Open Interest"] * puts["Gamma"] * 100

    opcoes = pd.concat([calls, puts], ignore_index=True)
    opcoes["Expiration Date"] = pd.to_datetime(opcoes["Expiration Date"], errors="coerce")

    # Inicializa estados
    if "mostrar_tudo" not in st.session_state:
        st.session_state["mostrar_tudo"] = False
    if "ultima_data" not in st.session_state:
        st.session_state["ultima_data"] = None

    # Datas disponíveis
    datas_disponiveis = sorted(opcoes["Expiration Date"].dropna().dt.date.unique())
    min_data = min(datas_disponiveis)
    max_data = max(datas_disponiveis)

    # Calendário
    st.markdown(
        """
        <style>
        div[data-testid="stDateInput"] {
            max-width: 300px;
        }
        </style>
        """,
        unsafe_allow_html=True
    )
    data_selecionada = st.date_input(
        "📅 Selecione a data de expiração",
        value=min_data,
        min_value=min_data,
        max_value=max_data
    )

    # Detecta mudança de data
    if st.session_state["ultima_data"] is None:
        st.session_state["ultima_data"] = data_selecionada
    elif data_selecionada != st.session_state["ultima_data"]:
        st.session_state["mostrar_tudo"] = False
        st.session_state["ultima_data"] = data_selecionada
        st.rerun()

    # Checkbox com chave segura
    mostrar_tudo_checkbox = st.checkbox(
        "🔓 Mostrar todos os Strikes",
        value=st.session_state["mostrar_tudo"],
        key="mostrar_tudo_checkbox"
    )
    st.session_state["mostrar_tudo"] = mostrar_tudo_checkbox

    # Validação de data
    if not st.session_state["mostrar_tudo"] and data_selecionada not in datas_disponiveis:
        st.warning("⚠️ Essa data não está disponível no CSV.")
        st.stop()

    # Filtros de ativos e visuais
    ativos_disponiveis = sorted(opcoes["Ativo"].dropna().unique())
    ativos_selecionados = st.multiselect("📌 Ativos", ativos_disponiveis, default=ativos_disponiveis)

    exibir_linhas = st.checkbox("📏 Exibir linhas horizontais de referência", value=False)
    exibir_risco = st.checkbox("⚠️ Exibir áreas de risco visuais", value=False)
    usar_escala_futuro = st.checkbox("📐 Usar escala relativa ao Spot Price", value=False)

    # Filtro principal
    if st.session_state["mostrar_tudo"]:
        filtrado = opcoes[opcoes["Ativo"].isin(ativos_selecionados)]
        st.info("🔓 Exibindo todos os strikes do CSV, ignorando a data de expiração.")
    else:
        filtrado = opcoes[
            (opcoes["Expiration Date"].dt.date == data_selecionada) &
            (opcoes["Ativo"].isin(ativos_selecionados))
        ]
    
    # ✅ Contador de registros exibidos (para teste)
    st.success(f"✅ Total de registros exibidos: {len(filtrado)}")

    # Cálculos globais
    max_gamma = filtrado["GEX"].max()
    min_gamma = filtrado["GEX"].min()

    call_wall_strike = filtrado[filtrado["Type"] == "call"].groupby("Strike")["Open Interest"].sum().idxmax()
    put_wall_strike = filtrado[filtrado["Type"] == "put"].groupby("Strike")["Open Interest"].sum().idxmax()

    gex_por_strike = filtrado.groupby("Strike")["GEX"].sum().sort_index()
    gex_sign = gex_por_strike.apply(lambda x: 1 if x > 0 else -1 if x < 0 else 0)
    gex_diff = gex_sign.diff().fillna(0)
    spot_candidates = gex_diff[gex_diff != 0].index
    spot_strike = spot_candidates[0] if not spot_candidates.empty else gex_por_strike.abs().idxmin()
    gamma_flip_strike = spot_strike

    iv_max = df[["IV", "IV.1"]].max().max()
    iv_min = df[["IV", "IV.1"]].min().min()

    # Gráficos por ativo
    for ativo in ativos_selecionados:
        st.subheader(f"📊 {ativo} — GEX por Strike")

        dados_ativo = filtrado[filtrado["Ativo"] == ativo].copy()
        if dados_ativo.empty:
            st.info(f"Sem dados para {ativo}")
            continue

        dados_ativo["GEX ajustado"] = dados_ativo.apply(
            lambda row: row["GEX"] if row["Type"] == "put" else -row["GEX"], axis=1
        )

        if usar_escala_futuro:
            dados_ativo["Strike Ajustado"] = dados_ativo["Strike"] - spot_strike
            eixo_y = "Strike Ajustado"
        else:
            eixo_y = "Strike"

        abs_max_gex = max(abs(dados_ativo["GEX ajustado"].min()), abs(dados_ativo["GEX ajustado"].max()))

        fig = px.bar(
            dados_ativo,
            x="GEX ajustado",
            y=eixo_y,
            orientation="h",
            color="Type",
            color_discrete_map={"put": "green", "call": "red"},
            title=f"GEX por Strike — {ativo}",
            labels={"GEX ajustado": "GEX"},
        )

        fig.update_layout(
            xaxis=dict(
                zeroline=True,
                zerolinecolor="rgba(200,200,200,0.3)",
                showgrid=True,
                gridcolor="rgba(200,200,200,0.3)",
                range=[-abs_max_gex * 1.1, abs_max_gex * 1.1]
            ),
            yaxis=dict(
                showgrid=True,
                gridcolor="rgba(200,200,200,0.3)"
            ),
            yaxis_title="Strike",
            xaxis_title="GEX",
            showlegend=True,
            bargap=0.1,
            height=800,
            width=500
        )

        cores_linhas = {
            "Put Wall": "green",
            "Call Wall": "purple",
            "Gamma Flip": "orange",
            "Spot Price": "red",
            "Max Gamma": "darkblue",
            "Min Gamma": "gray"
        }

        def ajustar(valor):
            return valor - spot_strike if usar_escala_futuro else valor

        def legenda_colorida(nome, valor, cor):
            return f"<span style='color:{cor}'>{nome}: {valor}</span><br>"

        legenda_texto = (
            legenda_colorida("Spot Price", 0 if usar_escala_futuro else spot_strike, cores_linhas["Spot Price"]) +
            legenda_colorida("Gamma Flip", ajustar(gamma_flip_strike), cores_linhas["Gamma Flip"]) +
            legenda_colorida("Put Wall", ajustar(put_wall_strike), cores_linhas["Put Wall"]) +
            legenda_colorida("Call Wall", ajustar(call_wall_strike), cores_linhas["Call Wall"]) +
            legenda_colorida("Max Gamma", ajustar(filtrado.loc[filtrado["GEX"] == max_gamma, "Strike"].values[0]), cores_linhas["Max Gamma"]) +
            legenda_colorida("Min Gamma", ajustar(filtrado.loc[filtrado["GEX"] == min_gamma, "Strike"].values[0]), cores_linhas["Min Gamma"]) +
            legenda_colorida("Max IV", f"{iv_max:.2f}", "white") +
            legenda_colorida("Min IV", f"{iv_min:.2f}", "white")
        )

        fig.add_annotation(
            xref="paper", yref="paper",
            x=0.01, y=0.99,
            text=legenda_texto,
            showarrow=False,
            align="left",
            font=dict(size=11),
            bgcolor="rgba(255, 255, 255, 0.6)",
            bordercolor="gray",
            borderwidth=1,
            opacity=0.5
        )

        fig.update_layout(annotations=[dict(text=legenda_texto, xref="paper", yref="paper", x=0.01, y=0.99, showarrow=False, align="left", font=dict(size=11), bordercolor="gray", borderwidth=1, opacity=0.8)])

                # Linhas horizontais
        linhas_horizontais = {
            "Put Wall": put_wall_strike,
            "Call Wall": call_wall_strike,
            "Gamma Flip": gamma_flip_strike,
            "Spot Price": spot_strike,
            "Max Gamma": filtrado.loc[filtrado["GEX"] == max_gamma, "Strike"].values[0],
            "Min Gamma": filtrado.loc[filtrado["GEX"] == min_gamma, "Strike"].values[0],
        }

        if exibir_linhas:
           for nome, valor in linhas_horizontais.items():
                cor = cores_linhas.get(nome, "blue")
                fig.add_hline(
                    y=ajustar(valor),
                    line_dash="dash",
                    line_color=cor,
                    line_width=0.8,
                    opacity=0.6
                )
                fig.add_annotation(
                    xref="paper", yref="y",
                    x=1.01, y=ajustar(valor),
                    text=nome,
                    showarrow=False,
                    font=dict(size=11, color=cor),
                    bgcolor="rgba(255, 255, 255, 0.6)",         # ✅ fundo branco atrás do nome
                    bordercolor=cor,         # ✅ borda da cor da linha
                    borderwidth=1,
                    opacity=0.9
                )


        # Áreas de risco
        largura = 2
        faixas_risco = {
            "Gamma Flip": {"valor": gamma_flip_strike, "cor": cores_linhas["Gamma Flip"]},
            "Spot Price": {"valor": spot_strike, "cor": cores_linhas["Spot Price"]},
            "Put Wall": {"valor": put_wall_strike, "cor": cores_linhas["Put Wall"]},
            "Call Wall": {"valor": call_wall_strike, "cor": cores_linhas["Call Wall"]},
        }

        if exibir_risco:
            for nome, faixa in faixas_risco.items():
                fig.add_shape(
                    type="rect",
                    xref="paper", yref="y",
                    x0=0, x1=1,
                    y0=ajustar(faixa["valor"]) - largura,
                    y1=ajustar(faixa["valor"]) + largura,
                    fillcolor=faixa["cor"],
                    opacity=0.2,
                    layer="below",
                    line_width=0
                )

        st.plotly_chart(fig, use_container_width=False)

        # 📊 Absolute Gamma Exposure — estilo matriz
        st.subheader(f"📊 Absolute Gamma Exposure — {ativo}")

        dados_abs = dados_ativo.copy()
        dados_abs["Abs GEX"] = abs(dados_abs["GEX"])
        dados_abs["Abs GEX ajustado"] = dados_abs.apply(
            lambda row: row["Abs GEX"] if row["Type"] == "put" else -row["Abs GEX"], axis=1
        )

        abs_max = max(abs(dados_abs["Abs GEX ajustado"].min()), abs(dados_abs["Abs GEX ajustado"].max()))

        fig_abs = px.bar(
            dados_abs,
            x="Abs GEX ajustado",
            y=eixo_y,
            orientation="h",
            color="Type",
            color_discrete_map={"put": "green", "call": "red"},
            title=f"Absolute Gamma Exposure — {ativo}",
            labels={"Abs GEX ajustado": "Abs GEX"},
        )

        fig_abs.update_layout(
            xaxis=dict(
                zeroline=True,
                zerolinecolor="rgba(200,200,200,0.3)",
                showgrid=True,
                gridcolor="rgba(200,200,200,0.3)",
                range=[-abs_max * 1.1, abs_max * 1.1]
            ),
            yaxis=dict(
                showgrid=True,
                gridcolor="rgba(200,200,200,0.3)"
            ),
            yaxis_title="Strike (relativo ao Spot)" if usar_escala_futuro else "Strike",
            xaxis_title="Exposição Absoluta de Gamma",
            showlegend=True,
            bargap=0.1,
            height=800,
            width=500
        )

        st.plotly_chart(fig_abs, use_container_width=False)
