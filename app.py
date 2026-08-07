import streamlit as st
import pandas as pd
import re
st.set_page_config(page_title="CRCasa | Equivalência de Pneus",layout="wide")

def norm(x): return str(x).upper().strip().replace(" ","").replace(",",".").replace("–","-").replace("—","-")
@st.cache_data
def load():
    d=pd.read_csv("base_medidas.csv")
    for c in ["largura_mm","serie_efetiva","aro_pol","de_mm","circunferencia_mm"]: d[c]=pd.to_numeric(d[c],errors="coerce")
    d["chave"]=d.medida.map(norm); return d
def interp(txt,d):
    s=norm(txt); sp=re.sub(r"^(IF|VF)","",s); ex=d[(d.chave==s)|(d.chave==sp)]
    if not ex.empty:
        r=ex.iloc[0]; return dict(normalizada=s,encontrada=True,medida=r.medida,construcao=r.construcao,tecnologia=r.tecnologia,largura_mm=r.largura_mm,serie=r.serie_efetiva,aro=r.aro_pol,de=r.de_mm,fonte=r.fonte_diametro)
    cons="Radial" if "R" in sp else ("Diagonal" if "-" in sp else "Não reconhecida")
    m=re.match(r"^(\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?[R-](\d+(?:\.\d+)?)$",sp)
    o=dict(normalizada=s,encontrada=False,construcao=cons)
    if m:
        larg=float(m.group(1)); ser=float(m.group(2)) if m.group(2) else None; aro=float(m.group(3))
        o.update(largura_mm=larg if larg>=100 else larg*25.4,serie=ser,aro=aro)
    return o
def classe(x,t):
    a=abs(x)
    return f"Dentro de ±{t*100:.1f}%" if a<=t else ("Revisar tecnicamente" if a<=.041 else "Fora da equivalência")
def mm(x):
    return "" if x is None or pd.isna(x) else f"{x:,.1f}".replace(",","X").replace(".",",").replace("X",".")
d=load()
st.title("CRCasa | Calculadora de Equivalência de Pneus")
st.caption("Protótipo funcional v1 • Base agrícola da calculadora técnica validada")
t1,t2,t3=st.tabs(["Buscar equivalentes","Comparar duas medidas","Base técnica"])
with t1:
    a,b,c,e=st.columns([2,1.2,1.2,1])
    med=a.text_input("Medida do pneu","18.4-30"); faro=b.selectbox("Filtro de aro",["Mesmo aro","Todos os aros"])
    fcons=c.selectbox("Construção procurada",["Radial","Diagonal","Todas"]); tol=e.number_input("Tolerância (%)",.1,10.0,2.0,.1)/100
    i=interp(med,d); de=i.get("de"); metodo="DE da base técnica" if de is not None and pd.notna(de) else None
    if de is None or pd.isna(de):
        x,y=st.columns(2); dec=x.number_input("DE do catálogo (mm), opcional",0.0,5000.0,0.0,1.0); sad=y.number_input("Série adotada (%), opcional",0.0,150.0,0.0,.5)
        if dec>0: de=dec; metodo="DE informado pelo catálogo"
        elif i.get("serie") and i.get("aro") and i.get("largura_mm"): de=i["aro"]*25.4+2*i["largura_mm"]*i["serie"]/100; metodo="Cálculo nominal por série explícita"
        elif sad>0 and i.get("aro") and i.get("largura_mm"): de=i["aro"]*25.4+2*i["largura_mm"]*sad/100; metodo="Cálculo com série adotada"
    q1,q2,q3,q4,q5=st.columns(5)
    q1.metric("Medida normalizada",i.get("normalizada","")); q2.metric("Construção",i.get("construcao",""))
    q3.metric("Largura",mm(i.get("largura_mm"))+" mm" if i.get("largura_mm") is not None else "")
    q4.metric("Aro",f'{i.get("aro"):g}"' if i.get("aro") is not None else ""); q5.metric("DE adotado",mm(de)+" mm" if de is not None and pd.notna(de) else "")
    if de is None or pd.isna(de): st.warning("Sem DE técnico para comparação. Informe o DE do catálogo ou uma série tecnicamente conhecida.")
    else:
        st.caption("Método: "+metodo); q=d[d.de_mm.notna()].copy()
        if faro=="Mesmo aro" and i.get("aro") is not None: q=q[(q.aro_pol-float(i["aro"])).abs()<.01]
        if fcons!="Todas": q=q[q.construcao.str.casefold()==fcons.casefold()]
        q["dif"]=(q.de_mm-de)/de; q["abs"]=q.dif.abs(); q=q.sort_values(["abs","medida"]).head(30); q["Classificação"]=q.dif.map(lambda x:classe(x,tol))
        o=q[["medida","construcao","tecnologia","serie_efetiva","aro_pol","largura_mm","de_mm","dif","Classificação"]].copy()
        o.columns=["Medida equivalente","Construção","Tecnologia","Série (%)","Aro","Largura (mm)","DE (mm)","Diferença %","Classificação"]; o.insert(0,"Ordem",range(1,len(o)+1)); o["Diferença %"]=o["Diferença %"].map(lambda x:f"{x*100:+.2f}%".replace(".",","))
        st.dataframe(o,use_container_width=True,hide_index=True)
        st.info("Equivalência dimensional não significa automaticamente intercambiabilidade. Validar aro aprovado, carga, pressão, aplicação e espaço físico.")
with t2:
    a,b=st.columns(2); x=interp(a.text_input("Medida original","18.4-30"),d); y=interp(b.text_input("Medida proposta","460/85R30"),d)
    if x.get("de") is not None and y.get("de") is not None:
        dif=(y["de"]-x["de"])/x["de"]; raio=(y["de"]-x["de"])/2; c1,c2,c3,c4=st.columns(4)
        c1.metric("DE original",mm(x["de"])+" mm"); c2.metric("DE proposta",mm(y["de"])+" mm"); c3.metric("Variação",f"{dif*100:+.2f}%".replace(".",",")); c4.metric("Alteração do raio",f"{raio:+.1f} mm".replace(".",","))
        st.write("**Mesmo aro:**","Sim" if abs(x.get("aro",0)-y.get("aro",999))<.01 else "Não"); st.write("**Resultado dimensional:**",classe(dif,.02))
    else: st.warning("Uma das medidas não possui DE técnico disponível na base.")
with t3:
    s=st.text_input("Pesquisar medida, tecnologia ou construção"); v=d.copy()
    if s: v=v[v.astype(str).apply(lambda col:col.str.contains(s,case=False,na=False)).any(axis=1)]
    st.dataframe(v[["medida","construcao","tecnologia","largura_mm","serie_efetiva","aro_pol","de_mm","fonte_diametro","observacao"]],use_container_width=True,hide_index=True)
st.divider(); st.caption("CRCasa Consultoria • Ferramenta técnica de apoio à análise dimensional de pneus")
