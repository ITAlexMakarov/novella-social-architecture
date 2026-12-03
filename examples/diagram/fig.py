from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "Liberation" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"]="Liberation Serif"
fig,ax=plt.subplots(figsize=(6.5,4.9),dpi=220)
ax.set_xlim(0,100); ax.set_ylim(-6,76); ax.axis("off")
def box(x,y,w,h,text,kind):
    st=dict(person=dict(fc="white",ec="black",lw=1.8,ls="-"),
            model=dict(fc="#d9d9d9",ec="black",lw=0.9,ls="-"),
            prog=dict(fc="white",ec="black",lw=0.9,ls="--"),
            data=dict(fc="#f2f2f2",ec="black",lw=0.9,ls=":"))[kind]
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.2,rounding_size=1.2",**st))
    ax.text(x+w/2,y+h/2,text,ha="center",va="center",fontsize=7.6,linespacing=1.15)
def arr(p,q,style="-|>",label=None,lp=None,ha="center"):
    ax.annotate("",xy=q,xytext=p,arrowprops=dict(arrowstyle=style,lw=0.9,color="black",shrinkA=0,shrinkB=0))
    if label: ax.text(lp[0],lp[1],label,fontsize=6.6,ha=ha,va="center",style="italic")
# people
box(2,56,22,13,"Заказчик:\nсвободное описание,\nподтверждение, подача","person")
box(2,4,22,12,"Учебный офис:\nрешение человека","person")
# middle
box(35,56,28,13,"Агент-формулировщик\n(модель): диалог,\nсборка постановки","model")
box(35,39,28,10,"Программа: разбор текста\nна поля, сохранение заявки","prog")
box(35,22,28,10,"Агент оценки риска\n(модель, веб-поиск): две оси","model")
box(35,4,28,12,"Программа: проверка\nформата ответа,\nветвление по уровню","prog")
# right
box(73,63,25,7,"Веб-поиск (инструмент)","data")
box(73,47,25,12,"Инструмент,\nподключенный\nпо протоколу MCP","prog")
box(73,29,25,14,"Пайплайн: приведение\nформулировки, поиск\nпохожих, подбор офиса,\nоформление ответа","prog")
box(73,10,25,12,"База знаний (RAG):\nзаявки, профили\nучебных офисов","data")
# arrows
arr((24.4,64.5),(34.8,64.5),"<|-|>","диалог",(29.6,66.6))
arr((63.2,66),(72.8,66.5))
arr((63.2,59),(72.8,54.5))
arr((85.5,46.8),(85.5,43.3))
arr((85.5,28.8),(85.5,22.3),"<|-|>")
ax.plot([13,13],[55.8,44],color="black",lw=0.9)
arr((13,44),(34.8,44),label="подача заявки",lp=(23.5,46))
arr((49,38.8),(49,32.3))
arr((49,21.8),(49,16.3))
arr((34.8,10),(24.4,10),label="постановка,\nоценка, действие",lp=(29.6,0.2))
leg=[Patch(fc="white",ec="black",lw=1.8,label="человек"),Patch(fc="#d9d9d9",ec="black",label="языковая модель"),
     Patch(fc="white",ec="black",ls="--",label="программа"),Patch(fc="#f2f2f2",ec="black",ls=":",label="данные и поиск")]
ax.legend(handles=leg,loc="lower center",ncol=4,fontsize=6.8,frameon=False,bbox_to_anchor=(0.5,-0.02),handlelength=1.6,columnspacing=1.2)
fig.savefig(Path(__file__).with_name("scheme.png"),bbox_inches="tight",pad_inches=0.05)
