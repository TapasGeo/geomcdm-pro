import os,csv,json,tempfile,time,math,numpy as np
from qgis.PyQt.QtWidgets import *
from qgis.PyQt.QtCore import Qt,QTimer
from qgis.PyQt.QtGui import QColor
from qgis.core import QgsProject,QgsRasterLayer,QgsColorRampShader,QgsRasterShader,QgsSingleBandPseudoColorRenderer
from osgeo import gdal,osr
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

STYLE="""
QDialog{background:#f4f6f8} QLabel{color:#1f2d3d;font-size:12px}
QPushButton{background:#e8eef3;color:#1f2d3d;border:1px solid #b8c4ce;border-radius:5px;padding:7px 12px;font-weight:bold}
QPushButton:hover{background:#d7e3ec}
QPushButton[kind="primary"]{background:#1a9850;color:white;border:none}
QPushButton[kind="danger"]{background:#e8eef5;color:#33526e;border:1px solid #a9bfd3}
QPushButton[kind="danger"]:hover{background:#d6e2ee}
QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox{background:white;color:#1f2d3d;border:1px solid #b8c4ce;border-radius:4px;padding:5px}
QComboBox QAbstractItemView{background:white;color:#1f2d3d;selection-background-color:#cfe8d8;selection-color:#000}
QTableWidget{background:white;color:#1f2d3d;gridline-color:#d5dde3}
QHeaderView::section{background:#dce8e1;color:#1f2d3d;padding:5px;font-weight:bold}
QCheckBox{color:#1f2d3d}
"""
def style(d):
    d.setWindowFlags(Qt.Window|Qt.WindowMinimizeButtonHint|Qt.WindowMaximizeButtonHint|Qt.WindowCloseButtonHint)
    d.setStyleSheet(STYLE)
    for b in d.findChildren(QPushButton):
        t=b.text()
        b.setProperty("kind","danger" if ("Remove" in t or "Clear" in t) else
            "primary" if any(x in t for x in ["Upload","Create","Calculate","Run","Proceed","Generate","Update","Apply","Save","Overlay","Validation","Reclassify","View","Open","Export"]) else "secondary")
        b.style().unpolish(b);b.style().polish(b)
def trapz(y,x): return float(np.trapezoid(y,x)) if hasattr(np,"trapezoid") else float(np.trapz(y,x))
PALETTES={"Suitability":["#1a9850","#66bd63","#a6d96a","#fee08b","#fdae61","#d73027","#4575b4","#74add1"],
"Ocean Blue":["#08306b","#08519c","#2171b5","#4292c6","#6baed6","#9ecae1","#c6dbef","#deebf7"],
"Warm":["#67000d","#a50f15","#cb181d","#ef3b2c","#fb6a4a","#fc9272","#fcbba1","#fee0d2"],
"Viridis":["#440154","#414487","#2a788e","#22a884","#7ad151","#fde725","#35b779","#21918c"]}
GROUPS={"Subjective Techniques (Expert Opinion)":["AHP","Fuzzy AHP","MIF","SWARA","PIPRECIA","FUCOM","LBWA","ANP","ROC","Rank Sum","Rank Reciprocal","Rank Exponent","SMART","SWING","SIMOS","Revised SIMOS","Delphi Method","Direct Rating","Point Allocation","Ratio Weighting","Trade-Off Method","Eigenvector Method","LLSM","Thurstone Pairwise","DEMATEL","FARE Method","LMAW Method","OPA Method","RANCOM Method","DIBR Method"],
"Objective Techniques (Data Based)":["Entropy","CRITIC","SD Method","MEREC","CILOS","IDOCRIW","Gini Index Method","Coefficient of Variation","Variance Method","Maximizing Deviation","CCSD Method","SECA Method","PSI Method"]}
METHOD={
"AHP":"Experts compare every criterion pair using Saaty 1-9 scale, where 1 means equal and 9 means extremely important.<br>Principal eigenvector gives the weight, and Consistency Ratio must be below 0.10 for acceptable judgement.",
"Fuzzy AHP":"Experts compare criteria pairs, but uncertain judgement is expressed by triangular fuzzy numbers (l, m, u).<br>Chang extent analysis converts fuzzy values into crisp weights, which handles vagueness better than AHP.",
"MIF":"Each criterion is checked against others and counted as major influence (1.0) or minor influence (0.5).<br>Relative effect of total influence is normalized to obtain the final weight.",
"SWARA":"Experts first rank criteria from most to least important, then give comparative importance of each criterion.<br>Coefficient and recalculated weight are derived step by step, then normalized.",
"PIPRECIA":"Experts rank criteria and compare each criterion only with the previous ranked criterion.<br>Relative significance is calculated sequentially, which needs fewer comparisons than pairwise methods.",
"FUCOM":"Experts rank criteria and give comparative priority (phi) between consecutive ranked criteria.<br>Full consistency conditions are satisfied, so the final weights are mathematically consistent.",
"LBWA":"Experts group criteria into importance levels and assign an influence value between 0 and 1.<br>Elasticity coefficient is calculated from level and influence, then weights are normalized.",
"ANP":"Criteria are compared considering interdependence and feedback among criteria, not only hierarchy.<br>Supermatrix is weighted and raised to limit supermatrix to obtain final priority weights.",
"ROC":"Experts only give rank of criteria, where rank 1 is most important.<br>Rank Order Centroid formula converts ranks into weights using average of reciprocal rank positions.",
"Rank Sum":"Experts rank criteria from most to least important.<br>Reversed rank values are normalized, so higher rank position receives higher weight.",
"Rank Reciprocal":"Experts rank criteria from most to least important.<br>Inverse of rank is normalized, giving much higher weight to top-ranked criteria.",
"Rank Exponent":"Experts rank criteria from most to least important.<br>Reversed rank is raised to an exponent, which increases weight difference between ranks.",
"SMART":"Experts directly give importance score to each criterion according to their judgement.<br>Scores are normalized by total score to obtain criterion weights.",
"SWING":"Experts imagine swinging a criterion from its worst level to best level and score that swing.<br>Higher swing score means higher importance, then scores are normalized.",
"SIMOS":"Experts arrange criteria cards from least important to most important, like a playing card order.<br>Card position values are converted into normalized weights.",
"Revised SIMOS":"Experts arrange criteria by SIMOS card method and also give ratio between most and least important.<br>This ratio corrects the position values before final weight calculation.",
"Delphi Method":"Experts give importance scores in rounds until group consensus is reached.<br>Final consensus scores are normalized to obtain weights.",
"Direct Rating":"Experts directly rate importance of each criterion, for example from 0 to 100.<br>Ratings are divided by total rating to obtain normalized weights.",
"Point Allocation":"Experts distribute total 100 points among all criteria according to importance.<br>Point share of each criterion directly becomes its weight.",
"Ratio Weighting":"Least important criterion is taken as base value 1, and others are rated as ratio of it.<br>Ratio values are normalized to obtain final weights.",
"Trade-Off Method":"Experts judge how much of one criterion can be traded to gain improvement in another criterion.<br>Trade-off scores are normalized to obtain criterion weights.",
"Eigenvector Method":"Experts build pairwise comparison matrix of criteria using relative importance values.<br>Principal eigenvector of the matrix gives normalized priority weights.",
"LLSM":"Experts build pairwise comparison matrix, then logarithmic least squares method is applied.<br>Geometric mean of each row gives the weight, reducing effect of inconsistent judgements.",
"Thurstone Pairwise":"Experts give pairwise preference between criteria, showing which criterion is preferred and by how much.<br>Column normalization and averaging convert preference into weight scale.",
"DEMATEL":"Experts give direct influence of each criterion on others using 0 to 4 scale.<br>Total relation matrix gives prominence and cause-effect relation, and prominence gives weight.",
"FARE Method":"One reference criterion is selected, and every other criterion is compared with that reference.<br>Factor relationship scores are normalized to obtain weights.",
"LMAW Method":"Experts give importance score to each criterion based on their experience.<br>Logarithmic transformation of scores is used to calculate additive weights.",
"OPA Method":"Experts only give ordinal ranking of criteria, without exact numerical importance.<br>Ordinal priority model derives weights that respect the given ranking order.",
"RANCOM Method":"Experts rank criteria, then every rank is compared with every other rank pair.<br>Ranking comparison score is normalized to obtain final weights.",
"DIBR Method":"Experts rank criteria and define interrelationship between consecutive ranked criteria.<br>Ranked relationship values are processed step by step to obtain weights.",
"Entropy":"Objective data of alternatives is converted into proportion values for each criterion.<br>Entropy measures uncertainty; lower entropy means higher diversification and higher weight.",
"CRITIC":"Objective data is normalized, then standard deviation shows contrast intensity of each criterion.<br>Correlation shows conflict with other criteria; both together give information amount and weight.",
"SD Method":"Objective data variation of each criterion is measured by standard deviation.<br>Criterion with higher standard deviation receives higher weight after normalization.",
"MEREC":"Overall performance of alternatives is calculated, then one criterion is removed at a time.<br>Change in performance after removal shows criterion effect and determines weight.",
"CILOS":"Objective data is normalized and loss of criterion impact is calculated for each criterion.<br>Higher relative impact loss means criterion is more important and gets higher weight.",
"IDOCRIW":"Entropy weight and CILOS weight are calculated separately from objective data.<br>Both weights are integrated by multiplication and normalization to get final weight.",
"Gini Index Method":"Objective data inequality of each criterion is measured by Gini index.<br>Higher inequality means criterion discriminates alternatives more, so it receives higher weight.",
"Coefficient of Variation":"Mean and standard deviation of objective data are calculated for each criterion.<br>CV = SD / mean is normalized, so higher relative variation gets higher weight.",
"Variance Method":"Variance of objective data is calculated for each criterion.<br>Higher variance means more data spread and higher weight after normalization.",
"Maximizing Deviation":"Objective data is normalized and deviation between all alternatives is calculated.<br>Criterion with maximum total deviation receives maximum weight.",
"CCSD Method":"Standard deviation shows data variation and correlation coefficient shows relationship among criteria.<br>Both are combined, so independent and variable criteria receive higher weight.",
"SECA Method":"Within-criterion variation and between-criterion conflict are calculated from objective data.<br>Simultaneous evaluation of criteria and alternatives gives final objective weight.",
"PSI Method":"Objective data is normalized and mean preference value is calculated for each criterion.<br>Preference variation from mean determines weight; lower variation deviation gives higher importance."
}
LABELS=["Very Low Suitability","Low Suitability","Moderate Suitability","High Suitability","Very High Suitability"]
COLOURS=["#d73027","#fdae61","#fee08b","#a6d96a","#1a9850"]
def norm(w):
    w=np.abs(np.array(w,float))+1e-12;return w/w.sum()
def objective(t,d):
    d=np.asarray(d,float);d=np.where(d<=0,np.nanmin(d[d>0]) if np.any(d>0) else 1,d);n,m=d.shape
    if t=="Entropy":
        p=d/d.sum(1,keepdims=True);return norm(1+np.sum(p*np.log(p+1e-12),1)/np.log(m))
    if t in["CRITIC","SECA Method"]:
        nd=(d-d.min(1,keepdims=True))/(d.max(1,keepdims=True)-d.min(1,keepdims=True)+1e-12)
        c=np.nan_to_num(np.corrcoef(nd),nan=0) if n>1 else np.ones((1,1));return norm(nd.std(1)*np.sum(1-c,1))
    if t=="SD Method":return norm(d.std(1))
    if t=="MEREC":
        nd=np.min(d,1,keepdims=True)/d;s=np.log(1+np.sum(np.abs(np.log(nd+1e-12)),1)/m);e=[]
        for j in range(n):
            o=[k for k in range(n) if k!=j]
            e.append(abs(s[j]-np.mean(np.log(1+np.sum(np.abs(np.log(nd[o]+1e-12)),1)/m)))+1e-9)
        return norm(e)
    if t=="CILOS":
        nd=d/d.max(1,keepdims=True);return norm(np.abs(1-nd.mean(1))+d.std(1)/d.mean(1))
    if t=="IDOCRIW":return norm(objective("Entropy",d)*objective("CILOS",d))
    if t=="Gini Index Method":
        s=d[:,::max(1,m//500)] if m>500 else d
        return norm([np.sum(np.abs(r[:,None]-r[None,:]))/(2*len(r)*np.sum(r)) for r in s])
    if t=="Coefficient of Variation":return norm(d.std(1)/d.mean(1))
    if t=="Variance Method":return norm(d.var(1))
    if t=="Maximizing Deviation":
        nd=d/d.max(1,keepdims=True);return norm(np.sum(np.abs(nd-nd.mean(1,keepdims=True)),1))
    if t=="CCSD Method":
        c=np.nan_to_num(np.corrcoef(d),nan=0) if n>1 else np.ones((1,1))
        mc=(np.sum(c,1)-1)/max(n-1,1);return norm(d.std(1)*np.sqrt(np.maximum(1-mc,.01)))
    if t=="PSI Method":
        nd=d/d.max(1,keepdims=True);return norm(np.abs(1-np.sum((nd-nd.mean(1,keepdims=True))**2,1)/m))
    raise ValueError("Unknown objective technique")
def fuzzy_mem(a,ft,direction,lo,hi):
    x=np.clip((a-lo)/(hi-lo+1e-12),0,1)
    m=x if ft=="Linear" else 1/(1+np.exp(-10*(x-.5))) if ft=="Sigmoidal" else x**2 if ft=="J-Shaped" else np.exp(-.5*((x-.5)/.2)**2)
    return np.clip(1-m if direction.startswith("Cost") else m,0,1)
def dms(v,lat):
    dr=("N" if v>=0 else "S") if lat else ("E" if v>=0 else "W");v=abs(v);d=int(v);mf=(v-d)*60;mi=int(mf);s=(mf-mi)*60
    return f"{d}°{mi:02d}'{s:05.2f}\"{dr}"
def latlon(x,y,proj):
    try:
        s=osr.SpatialReference(wkt=proj);t=osr.SpatialReference();t.ImportFromEPSG(4326)
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER);t.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        lo,la,_=osr.CoordinateTransformation(s,t).TransformPoint(x,y);return la,lo
    except Exception:return y,x

class TableWindow(QDialog):
    def __init__(self,title,headers,rows,parent=None):
        super().__init__(parent);self.setWindowTitle(title);self.resize(800,450);self.headers=headers;self.rows=rows
        l=QVBoxLayout(self);t=QTableWidget(len(rows),len(headers));t.setHorizontalHeaderLabels(headers)
        for i,r in enumerate(rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        t.resizeColumnsToContents();l.addWidget(t)
        b=QPushButton("Export Table as CSV");b.clicked.connect(self.export);l.addWidget(b);style(self)
    def export(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(self.headers);w.writerows(self.rows)

class ChartWindow(QDialog):
    def __init__(self,title,names,weights,parent=None):
        super().__init__(parent);self.names=names;self.weights=np.array(weights,float)
        self.setWindowTitle(title+" - Chart");self.resize(850,620);l=QVBoxLayout(self);e=QHBoxLayout()
        self.kind=QComboBox();self.kind.addItems(["Horizontal Bar","Vertical Bar","Pie","Donut","Line","Radar"])
        self.pal=QComboBox();self.pal.addItems(PALETTES.keys());self.tt=QLineEdit(title+" Criteria Weight")
        self.fs=QSpinBox();self.fs.setRange(8,24);self.fs.setValue(11)
        for w in[QLabel("Chart:"),self.kind,QLabel("Colour:"),self.pal,QLabel("Title:"),self.tt,QLabel("Font:"),self.fs]:e.addWidget(w)
        l.addLayout(e);self.fig=Figure(figsize=(8,5));self.canvas=FigureCanvas(self.fig);l.addWidget(self.canvas)
        r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);style(self);self.draw()
    def exp(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def draw(self):
        o=np.argsort(-self.weights);names=[self.names[i] for i in o];v=self.weights[o]*100
        c=(PALETTES[self.pal.currentText()]*4)[:len(names)];f=self.fs.value();k=self.kind.currentText();self.fig.clear()
        if k=="Radar":
            ax=self.fig.add_subplot(111,polar=True);a=np.linspace(0,2*np.pi,len(names),endpoint=False)
            ax.plot(np.r_[a,a[0]],np.r_[v,v[0]],color=c[0],lw=2);ax.fill(np.r_[a,a[0]],np.r_[v,v[0]],color=c[0],alpha=.3)
            ax.set_xticks(a);ax.set_xticklabels(names,fontsize=f)
        else:
            ax=self.fig.add_subplot(111)
            if k=="Horizontal Bar":
                bars=ax.barh(names[::-1],v[::-1],color=c[::-1],edgecolor="black");ax.set_xlabel("Weight (%)",fontsize=f)
                for b,x in zip(bars,v[::-1]):ax.text(x+.4,b.get_y()+b.get_height()/2,f"{x:.1f}%",va="center",fontsize=f)
            elif k=="Vertical Bar":
                bars=ax.bar(names,v,color=c,edgecolor="black");ax.set_ylabel("Weight (%)",fontsize=f);ax.tick_params(axis="x",rotation=30)
                for b,x in zip(bars,v):ax.text(b.get_x()+b.get_width()/2,x+.4,f"{x:.1f}%",ha="center",fontsize=f)
            elif k in["Pie","Donut"]:
                ax.pie(v,labels=names,autopct="%1.1f%%",colors=c,textprops={"fontsize":f},wedgeprops=dict(width=.45 if k=="Donut" else 1,edgecolor="white"))
            else:
                ax.plot(names,v,marker="o",color=c[0],lw=2);ax.fill_between(names,v,alpha=.25,color=c[1]);ax.tick_params(axis="x",rotation=30)
            if k not in["Pie","Donut"]:ax.grid(alpha=.3)
        ax.set_title(self.tt.text(),fontsize=f+2);self.fig.tight_layout();self.canvas.draw()

class SensitivityWindow(QDialog):
    def __init__(self,tech,names,weights,parent=None):
        super().__init__(parent);self.tech=tech;self.names=names;self.w=np.array(weights,float)
        self.ch=np.array([-25,-20,-15,-10,-5,0,5,10,15,20,25],float);self.setWindowTitle(tech+" - Sensitivity");self.resize(900,650)
        l=QVBoxLayout(self);e=QHBoxLayout();self.kind=QComboBox();self.kind.addItems(["Multi-Line","Tornado","Heatmap","Rank Stability"])
        self.focus=QComboBox();self.focus.addItems(names)
        for w in[QLabel("Chart:"),self.kind,QLabel("Varied:"),self.focus]:e.addWidget(w)
        l.addLayout(e);self.fig=Figure(figsize=(8.5,5));self.canvas=FigureCanvas(self.fig);l.addWidget(self.canvas)
        r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);style(self);self.draw()
    def exp(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def varied(self,focus):
        out=[]
        for ch in self.ch:
            w=self.w.copy();w[focus]=self.w[focus]*(1+ch/100);o=[j for j in range(len(w)) if j!=focus]
            for j in o:w[j]=self.w[j]/self.w[o].sum()*(1-w[focus])
            out.append(w)
        return np.array(out)
    def draw(self):
        f=self.focus.currentIndex();data=self.varied(f)*100;k=self.kind.currentText();self.fig.clear();ax=self.fig.add_subplot(111)
        if k=="Multi-Line":
            for j,n in enumerate(self.names):ax.plot(self.ch,data[:,j],marker="o",lw=2.5 if j==f else 1.5,label=n)
            ax.axvline(0,color="black",ls="--");ax.set_xlabel(f"Change in {self.names[f]} (%)");ax.set_ylabel("Weight (%)");ax.legend(ncol=2)
        elif k=="Tornado":
            lo=[];hi=[]
            for i in range(len(self.names)):
                d=self.varied(i)[:,i]*100;lo.append(d[0]);hi.append(d[-1])
            o=np.argsort(np.array(hi)-np.array(lo));base=self.w[o]*100
            ax.barh([self.names[i] for i in o],np.array(hi)[o]-base,left=base,color="#1a9850",edgecolor="black",label="+25%")
            ax.barh([self.names[i] for i in o],base-np.array(lo)[o],left=np.array(lo)[o],color="#e8a838",edgecolor="black",label="-25%");ax.legend()
        elif k=="Heatmap":
            cm=data-self.w*100;im=ax.imshow(cm.T,cmap="RdYlGn",aspect="auto")
            ax.set_xticks(range(len(self.ch)));ax.set_xticklabels([f"{x:+.0f}%" for x in self.ch])
            ax.set_yticks(range(len(self.names)));ax.set_yticklabels(self.names);self.fig.colorbar(im,ax=ax)
        else:
            ranks=np.array([len(self.names)-np.argsort(np.argsort(r)) for r in data])
            for j,n in enumerate(self.names):ax.plot(self.ch,ranks[:,j],marker="o",label=n)
            ax.axvline(0,color="black",ls="--");ax.invert_yaxis();ax.legend(ncol=2);ax.set_ylabel("Rank")
        ax.grid(alpha=.3);ax.set_title(k+" - "+self.tech);self.fig.tight_layout();self.canvas.draw()

class ReclassifyWindow(QDialog):
    def __init__(self,name,rules,values,fuzzy=None,parent=None):
        super().__init__(parent);self.setWindowTitle("Reclassify - "+name);self.resize(650,520);self.values=np.array(values,float)
        l=QVBoxLayout(self);l.addWidget(QLabel("Manual / Equal / Quantile / Jenks / SD / Fuzzy. Benefit: higher better. Cost: lower better."))
        r=QHBoxLayout();self.method=QComboBox();self.method.addItems(["Manual","Equal Interval","Quantile","Jenks Natural Breaks","Standard Deviation","Fuzzy Membership"])
        self.direction=QComboBox();self.direction.addItems(["Benefit (Higher is Better)","Cost (Lower is Better)"])
        self.ftype=QComboBox();self.ftype.addItems(["Linear","Sigmoidal","J-Shaped","Gaussian"])
        if fuzzy:self.method.setCurrentText("Fuzzy Membership");self.direction.setCurrentText(fuzzy["direction"]);self.ftype.setCurrentText(fuzzy["type"])
        b=QPushButton("Apply Method");b.clicked.connect(self.apply)
        for w in[QLabel("Method:"),self.method,QLabel("Direction:"),self.direction,QLabel("Fuzzy:"),self.ftype,b]:r.addWidget(w)
        l.addLayout(r)
        if len(self.values):l.addWidget(QLabel(f"Min {self.values.min():.4f}  Max {self.values.max():.4f}  Mean {self.values.mean():.4f}  SD {self.values.std():.4f}"))
        self.table=QTableWidget(len(rules),3);self.table.setHorizontalHeaderLabels(["From","To","Score"])
        for i,(a,b2,s) in enumerate(rules):
            for j,v in enumerate([a,b2,s]):self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if j<2 else str(v)))
        l.addWidget(self.table);r2=QHBoxLayout()
        b1=QPushButton("Add Class");b1.clicked.connect(lambda:self.table.insertRow(self.table.rowCount()))
        b2=QPushButton("Save Reclassification");b2.clicked.connect(self.accept);r2.addWidget(b1);r2.addWidget(b2);l.addLayout(r2);style(self)
    def apply(self):
        try:
            m=self.method.currentText()
            if m=="Manual":return
            if m=="Fuzzy Membership":QMessageBox.information(self,"Fuzzy","Score 1 to 5 will apply. Click Save.");return
            lo,hi=float(self.values.min()),float(self.values.max())
            if m=="Equal Interval":br=np.linspace(lo,hi,6)
            elif m=="Quantile":br=np.quantile(self.values,[0,.2,.4,.6,.8,1])
            elif m=="Jenks Natural Breaks":
                data=np.sort(self.values);data=data[np.linspace(0,len(data)-1,min(5000,len(data))).astype(int)]
                cen=np.quantile(data,[.1,.3,.5,.7,.9])
                for _ in range(100):
                    g=np.argmin(np.abs(data[:,None]-cen[None,:]),1);new=np.array([data[g==i].mean() if np.any(g==i) else cen[i] for i in range(5)])
                    if np.allclose(new,cen):break
                    cen=np.sort(new)
                br=np.array([lo]+[(cen[i]+cen[i+1])/2 for i in range(4)]+[hi])
            else:
                mean,sd=self.values.mean(),self.values.std();br=np.array(sorted([min(max(x,lo),hi) for x in[lo,mean-1.5*sd,mean-.5*sd,mean+.5*sd,mean+1.5*sd,hi]]))
            scores=[5,4,3,2,1] if self.direction.currentText().startswith("Cost") else[1,2,3,4,5]
            self.table.setRowCount(5)
            for i in range(5):
                self.table.setItem(i,0,QTableWidgetItem(f"{br[i]:.4f}"));self.table.setItem(i,1,QTableWidgetItem(f"{br[i+1]:.4f}"));self.table.setItem(i,2,QTableWidgetItem(str(scores[i])))
        except Exception as e:QMessageBox.warning(self,"Error",str(e))
    def get_fuzzy(self):
        return {"type":self.ftype.currentText(),"direction":self.direction.currentText(),"low":float(self.values.min()),"high":float(self.values.max())} if self.method.currentText()=="Fuzzy Membership" else None
    def get_rules(self):
        out=[]
        for i in range(self.table.rowCount()):
            a=float(self.table.item(i,0).text());b=float(self.table.item(i,1).text());s=float(self.table.item(i,2).text())
            if a>b or s<=0:raise ValueError("Check From, To and Score.")
            out.append((a,b,s))
        return out

class ResultWindow(QDialog):
    def __init__(self,rows,parent=None):
        super().__init__(parent);self.rows=rows;self.setWindowTitle("Final Map - Data and Chart");self.resize(900,700)
        l=QVBoxLayout(self);t=QTableWidget(len(rows),5);t.setHorizontalHeaderLabels(["Class","Suitability","Pixel Count","Area (km2)","Area (%)"])
        for i,r in enumerate(rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        t.resizeColumnsToContents();l.addWidget(t);e=QHBoxLayout()
        self.kind=QComboBox();self.kind.addItems(["Vertical Bar","Horizontal Bar","Pie","Donut"])
        self.val=QComboBox();self.val.addItems(["Area (%)","Area (km2)","Pixel Count"]);self.tt=QLineEdit("Suitability Class Distribution")
        for w in[QLabel("Chart:"),self.kind,QLabel("Value:"),self.val,QLabel("Title:"),self.tt]:e.addWidget(w)
        l.addLayout(e);self.fig=Figure(figsize=(8,4.5));self.canvas=FigureCanvas(self.fig);l.addWidget(self.canvas)
        r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);style(self);self.draw()
    def exp(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def draw(self):
        col={"Pixel Count":2,"Area (km2)":3,"Area (%)":4}[self.val.currentText()];v=np.array([float(r[col]) for r in self.rows]);k=self.kind.currentText()
        self.fig.clear();ax=self.fig.add_subplot(111)
        if k=="Vertical Bar":ax.bar(LABELS,v,color=COLOURS,edgecolor="black");ax.tick_params(axis="x",rotation=20)
        elif k=="Horizontal Bar":ax.barh(LABELS[::-1],v[::-1],color=COLOURS[::-1],edgecolor="black")
        else:ax.pie(v,labels=LABELS,autopct="%1.1f%%",colors=COLOURS,wedgeprops=dict(width=.45 if k=="Donut" else 1,edgecolor="white"))
        ax.set_title(self.tt.text());ax.grid(alpha=.3);self.fig.tight_layout();self.canvas.draw()

class ValidationWindow(QDialog):
    def __init__(self,result=None,gt=None,proj=None,parent=None):
        super().__init__(parent);self.result=result;self.gt=gt;self.proj=proj;self.metrics=None
        self.setWindowTitle("GeoMCDM Pro - Model Validation");self.resize(1050,780)
        outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();l=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc)
        l.addWidget(QLabel("<b>Validation:</b> ROC-AUC, PR-AUC, Accuracy, Sensitivity, Specificity, Precision, F1, Kappa, MCC, TSS, Brier, Log Loss, RMSE, MAE, Correlation.<br>Observed must come from field data. Probability=(Score-1)/4."))
        r=QHBoxLayout();b=QPushButton("1. Upload Suitability Map");b.clicked.connect(self.upload)
        self.maplab=QLabel("Map: loaded from Overlay" if result is not None else "Map: not loaded");r.addWidget(b);r.addWidget(self.maplab);l.addLayout(r)
        r=QHBoxLayout();self.method=QComboBox();self.method.addItems(["Random","Stratified Random","Purposive","Balanced","Spatial Block"])
        self.npnt=QSpinBox();self.npnt.setRange(10,5000);self.npnt.setValue(100)
        self.th=QDoubleSpinBox();self.th.setRange(1,5);self.th.setSingleStep(.1);self.th.setValue(3)
        b=QPushButton("2. Generate Points");b.clicked.connect(self.generate)
        for w in[QLabel("Sampling:"),self.method,QLabel("Points:"),self.npnt,QLabel("Threshold:"),self.th,b]:r.addWidget(w)
        l.addLayout(r);self.table=QTableWidget();self.table.setMinimumHeight(220);l.addWidget(self.table)
        r=QHBoxLayout()
        for txt,fn in[("Export Points (CSV)",self.exp_points),("Import Observed CSV",self.imp_obs),("Calculate Validation",self.calc),("Export Statistics (CSV)",self.exp_stats)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);e=QHBoxLayout();self.chart=QComboBox();self.chart.addItems(["ROC Curve","Precision-Recall Curve","Confusion Matrix","Metrics Bar Chart","Score Distribution","Taylor Diagram","Calibration Curve","Lift Chart","Cumulative Gain Chart","KS Plot","Density Plot","Box Plot","Threshold vs Metrics","Radar Chart","Predicted vs Observed Scatter"])
        self.pal=QComboBox();self.pal.addItems(PALETTES.keys());self.tt=QLineEdit("Model Validation")
        b=QPushButton("Update Chart");b.clicked.connect(self.draw)
        for w in[QLabel("Diagram:"),self.chart,QLabel("Colour:"),self.pal,QLabel("Title:"),self.tt,b]:e.addWidget(w)
        l.addLayout(e);self.fig=Figure(figsize=(8,4.8));self.canvas=FigureCanvas(self.fig);self.canvas.setMinimumHeight(360);l.addWidget(self.canvas)
        self.status=QLabel("Status: Generate points.");self.status.setWordWrap(True);l.addWidget(self.status)
        r=QHBoxLayout()
        for txt,fn in[("Export Chart (PNG)",lambda:self.exp_chart("png")),("Export Chart (PDF)",lambda:self.exp_chart("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);style(self)
    def upload(self):
        p,_=QFileDialog.getOpenFileName(self,"Select Map","","Raster Files (*.tif *.tiff *.img);;All Files (*)")
        if not p:return
        ds=gdal.Open(p);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
        if nd is not None:a[a==nd]=0
        self.result=a;self.gt=ds.GetGeoTransform();self.proj=ds.GetProjection();self.maplab.setText("Map: "+os.path.basename(p))
    def generate(self):
        try:
            if self.result is None:raise ValueError("Upload map first.")
            rng=np.random.default_rng(42);n=self.npnt.value();m=self.method.currentText();valid=np.argwhere(self.result>0);chosen=[]
            if m=="Random":chosen=valid[rng.choice(len(valid),min(n,len(valid)),replace=False)].tolist()
            elif m=="Stratified Random":
                for c in range(1,6):
                    cells=np.argwhere((self.result>c-1)&(self.result<=c))
                    if len(cells):chosen+=cells[rng.choice(len(cells),min(max(1,n//5),len(cells)),replace=False)].tolist()
                rng.shuffle(chosen)
            elif m=="Balanced":
                hi=np.argwhere(self.result>self.th.value());lo=np.argwhere((self.result>0)&(self.result<=self.th.value()))
                if not len(hi) or not len(lo):raise ValueError("Need high and low pixels.")
                chosen=hi[rng.choice(len(hi),min(n//2,len(hi)),replace=False)].tolist()+lo[rng.choice(len(lo),min(n-n//2,len(lo)),replace=False)].tolist();rng.shuffle(chosen)
            elif m=="Spatial Block":
                rows,cols=self.result.shape
                for br in range(5):
                    for bc in range(5):
                        r1,r2,c1,c2=br*rows//5,(br+1)*rows//5,bc*cols//5,(bc+1)*cols//5
                        cells=np.argwhere(self.result[r1:r2,c1:c2]>0)
                        if len(cells):
                            for rr,cc in cells[rng.choice(len(cells),min(max(1,n//25),len(cells)),replace=False)]:chosen.append([r1+rr,c1+cc])
                rng.shuffle(chosen);chosen=chosen[:n]
            else:
                order=np.argsort(self.result[self.result>0]);vl=valid.tolist();h=n//2;chosen=[vl[i] for i in order[:h]]+[vl[i] for i in order[-h:]];rng.shuffle(chosen)
            self.table.setRowCount(len(chosen));self.table.setColumnCount(9)
            self.table.setHorizontalHeaderLabels(["Sl No","Latitude (DMS)","Longitude (DMS)","Latitude","Longitude","Score","Rank","Label","Observed"]);labs=[]
            for i,(rr,cc) in enumerate(chosen):
                x=self.gt[0]+(cc+.5)*self.gt[1];y=self.gt[3]+(rr+.5)*self.gt[5];la,lo=latlon(x,y,self.proj)
                s=float(self.result[rr,cc]);lab=1 if s>self.th.value() else 0;labs.append(lab)
                vals=[i+1,dms(la,True),dms(lo,False),f"{la:.6f}",f"{lo:.6f}",f"{s:.3f}",min(max(int(np.ceil(s)),1),5),lab,""]
                for j,v in enumerate(vals):
                    it=QTableWidgetItem(str(v))
                    if j!=8:it.setFlags(it.flags()&~Qt.ItemIsEditable)
                    self.table.setItem(i,j,it)
            self.table.resizeColumnsToContents();self.status.setText(f"Status: {len(chosen)} points. Label 1={sum(labs)}, Label 0={len(labs)-sum(labs)}.")
        except Exception as e:QMessageBox.warning(self,"Sampling Error",str(e))
    def exp_points(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8-sig") as f:
                w=csv.writer(f);w.writerow(["sl_no","latitude_dms","longitude_dms","latitude","longitude","score","rank","label","observed"])
                for i in range(self.table.rowCount()):w.writerow([self.table.item(i,j).text() if self.table.item(i,j) else "" for j in range(9)])
    def imp_obs(self):
        p,_=QFileDialog.getOpenFileName(self,"Select CSV","","CSV File (*.csv)")
        if not p:return
        try:
            with open(p,newline="",encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    sl=int(float(row.get("sl_no") or row.get("Sl No")));ob=row.get("observed") or row.get("Observed")
                    if ob and str(ob).strip() and 1<=sl<=self.table.rowCount():self.table.setItem(sl-1,8,QTableWidgetItem(str(int(float(ob)))))
        except Exception as e:QMessageBox.warning(self,"Import Error",str(e))
    def calc(self):
        try:
            s=[];lab=[];ob=[]
            for i in range(self.table.rowCount()):
                txt=self.table.item(i,8).text().strip() if self.table.item(i,8) else ""
                if not txt:continue
                o=int(float(txt))
                if o not in[0,1]:raise ValueError("Observed must be 1 or 0.")
                s.append(float(self.table.item(i,5).text()));lab.append(int(self.table.item(i,7).text()));ob.append(o)
            s=np.array(s);lab=np.array(lab);ob=np.array(ob)
            if len(ob)<10:raise ValueError("Fill Observed for at least 10 points.")
            if len(np.unique(ob))<2 or len(np.unique(lab))<2:raise ValueError("Need both 1 and 0. Use Balanced sampling.")
            tp=int(np.sum((lab==1)&(ob==1)));tn=int(np.sum((lab==0)&(ob==0)));fp=int(np.sum((lab==1)&(ob==0)));fn=int(np.sum((lab==0)&(ob==1)))
            acc=(tp+tn)/len(ob);se=tp/(tp+fn) if tp+fn else 0;sp=tn/(tn+fp) if tn+fp else 0;pr=tp/(tp+fp) if tp+fp else 0;npv=tn/(tn+fn) if tn+fn else 0
            f1=2*pr*se/(pr+se) if pr+se else 0;pe=((tp+fp)*(tp+fn)+(fn+tn)*(fp+tn))/len(ob)**2;kap=(acc-pe)/(1-pe) if pe!=1 else 0
            prob=np.clip((s-1)/4,.001,.999);fpr=[0];tpr=[0];prec=[1];rec=[0]
            for th in np.sort(np.unique(s))[::-1]:
                pred=s>=th;a=np.sum(pred&(ob==1));b=np.sum(pred&(ob==0));c=np.sum((~pred)&(ob==1));d=np.sum((~pred)&(ob==0))
                tpr.append(a/(a+c) if a+c else 0);fpr.append(b/(b+d) if b+d else 0);prec.append(a/(a+b) if a+b else 1);rec.append(a/(a+c) if a+c else 0)
            fpr.append(1);tpr.append(1);den=math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
            self.metrics={"ROC-AUC":trapz(tpr,fpr),"PR-AUC":trapz(prec,rec),"Accuracy":acc,"Balanced Accuracy":(se+sp)/2,"Sensitivity":se,"Specificity":sp,"Precision":pr,"NPV":npv,"F1-Score":f1,"Kappa":kap,"MCC":(tp*tn-fp*fn)/den if den else 0,"TSS":se+sp-1,"FPR":fp/(fp+tn) if fp+tn else 0,"FNR":fn/(fn+tp) if fn+tp else 0,"Brier Score":float(np.mean((prob-ob)**2)),"Log Loss":float(-np.mean(ob*np.log(prob)+(1-ob)*np.log(1-prob))),"RMSE":float(np.sqrt(np.mean((prob-ob)**2))),"MAE":float(np.mean(np.abs(prob-ob))),"Correlation":float(np.corrcoef(prob,ob)[0,1])}
            self.conf=(tp,fp,fn,tn);self.roc=(fpr,tpr);self.prc=(rec,prec);self.data=(s,ob,prob)
            self.status.setText("Result: "+" | ".join(f"{k}: {v:.3f}" for k,v in self.metrics.items()));self.draw()
        except Exception as e:QMessageBox.warning(self,"Validation Error",str(e))
    def draw(self):
        if not self.metrics:self.status.setText("Status: Calculate first.");return
        k=self.chart.currentText();c=PALETTES[self.pal.currentText()]*4;s,ob,prob=self.data;m=self.metrics;self.fig.clear()
        if k=="Taylor Diagram":
            ax=self.fig.add_subplot(111,polar=True);so=np.std(ob);sp=np.std(prob);corr=max(min(m["Correlation"],1),-1)
            ax.scatter([0],[so],s=120,color=c[5],label="Observed",edgecolor="black");ax.scatter([np.arccos(corr)],[sp],s=120,color=c[0],label="Model",edgecolor="black")
            ax.set_thetamin(0);ax.set_thetamax(90);ax.set_ylim(0,max(so,sp)*1.25);ax.legend()
        elif k=="Radar Chart":
            names=["ROC-AUC","PR-AUC","Accuracy","Sensitivity","Specificity","Precision","F1-Score"];v=[m[x] for x in names]
            ax=self.fig.add_subplot(111,polar=True);a=np.linspace(0,2*np.pi,len(names),endpoint=False)
            ax.plot(np.r_[a,a[0]],v+[v[0]],color=c[0],lw=2,marker="o");ax.fill(np.r_[a,a[0]],v+[v[0]],color=c[0],alpha=.3)
            ax.set_xticks(a);ax.set_xticklabels(names);ax.set_ylim(0,1)
        else:
            ax=self.fig.add_subplot(111)
            if k=="ROC Curve":
                ax.plot(self.roc[0],self.roc[1],color=c[0],lw=2.5,label=f"AUC={m['ROC-AUC']:.3f}");ax.plot([0,1],[0,1],"k--");ax.set_xlabel("False Positive Rate");ax.set_ylabel("True Positive Rate")
            elif k=="Precision-Recall Curve":
                ax.plot(self.prc[0],self.prc[1],color=c[0],lw=2.5,label=f"AUC={m['PR-AUC']:.3f}");ax.set_xlabel("Recall");ax.set_ylabel("Precision")
            elif k=="Confusion Matrix":
                tp,fp,fn,tn=self.conf;mat=np.array([[tn,fp],[fn,tp]]);im=ax.imshow(mat,cmap="Greens")
                ax.set_xticks([0,1]);ax.set_xticklabels(["Predicted 0","Predicted 1"]);ax.set_yticks([0,1]);ax.set_yticklabels(["Observed 0","Observed 1"])
                for i,row in enumerate([["TN","FP"],["FN","TP"]]):
                    for j in range(2):ax.text(j,i,f"{row[j]}\n{mat[i,j]}",ha="center",va="center",fontweight="bold")
                self.fig.colorbar(im,ax=ax)
            elif k=="Metrics Bar Chart":
                names=list(m.keys());ax.barh(names[::-1],list(m.values())[::-1],color=c[:len(names)][::-1],edgecolor="black")
            elif k=="Score Distribution":
                ax.hist(s[ob==1],bins=10,alpha=.75,color=c[0],label="Observed 1",edgecolor="black");ax.hist(s[ob==0],bins=10,alpha=.75,color=c[5],label="Observed 0",edgecolor="black");ax.axvline(self.th.value(),color="black",ls="--")
            elif k=="Calibration Curve":
                bins=np.linspace(0,1,6);cen=[];fra=[]
                for i in range(5):
                    mask=(prob>=bins[i])&(prob<=bins[i+1])
                    if np.sum(mask):cen.append(prob[mask].mean());fra.append(ob[mask].mean())
                ax.plot([0,1],[0,1],"k--");ax.plot(cen,fra,marker="o",color=c[0],lw=2.5)
            elif k in["Lift Chart","Cumulative Gain Chart"]:
                o=np.argsort(-s);gain=np.cumsum(ob[o])/np.sum(ob);pct=np.arange(1,len(ob)+1)/len(ob)*100
                if k=="Cumulative Gain Chart":ax.plot(pct,gain*100,color=c[0],lw=2.5);ax.plot([0,100],[0,100],"k--")
                else:ax.plot(pct,gain/(pct/100),color=c[0],lw=2.5);ax.axhline(1,color="black",ls="--")
            elif k=="KS Plot":
                th=np.sort(s);ax.plot(th,[np.mean(s[ob==1]<=x) for x in th],color=c[0],lw=2.5,label="Observed 1");ax.plot(th,[np.mean(s[ob==0]<=x) for x in th],color=c[5],lw=2.5,label="Observed 0")
            elif k=="Density Plot":
                x=np.linspace(1,5,200)
                for val,col,lab in[(1,c[0],"Observed 1"),(0,c[5],"Observed 0")]:
                    data=s[ob==val];bw=max(np.std(data),.2);den=np.mean(np.exp(-.5*((x[:,None]-data[None,:])/bw)**2),1)
                    ax.plot(x,den,color=col,lw=2.5,label=lab);ax.fill_between(x,den,alpha=.25,color=col)
            elif k=="Box Plot":
                ax.boxplot([s[ob==0],s[ob==1]],labels=["Observed 0","Observed 1"],patch_artist=True)
            elif k=="Threshold vs Metrics":
                ths=np.linspace(1.5,4.5,31);accs=[];f1s=[]
                for th in ths:
                    pred=(s>th).astype(int);a=np.sum((pred==1)&(ob==1));b=np.sum((pred==1)&(ob==0));cc=np.sum((pred==0)&(ob==1));d=np.sum((pred==0)&(ob==0))
                    accs.append((a+d)/len(ob));p=a/(a+b) if a+b else 0;r=a/(a+cc) if a+cc else 0;f1s.append(2*p*r/(p+r) if p+r else 0)
                ax.plot(ths,accs,marker="o",color=c[0],label="Accuracy");ax.plot(ths,f1s,marker="s",color=c[5],label="F1")
            else:
                ax.scatter(prob,ob+np.random.default_rng(1).normal(0,.03,len(ob)),color=c[0],edgecolor="black");ax.plot([0,1],[0,1],"k--")
            ax.grid(alpha=.3)
            if ax.get_legend_handles_labels()[0]:ax.legend()
        ax.set_title(self.tt.text()+"\n"+k,fontweight="bold");self.fig.tight_layout();self.canvas.draw()
    def exp_stats(self):
        if not self.metrics:QMessageBox.warning(self,"Error","Calculate first.");return
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Technique","Value"])
                for k,v in self.metrics.items():w.writerow([k,round(v,4)])
    def exp_chart(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")

class OverlayWindow(QDialog):
    def __init__(self,names=None,weights=None,parent=None):
        super().__init__(parent);self.cnames=names or[];self.cweights=weights;self.setWindowTitle("GeoMCDM Pro - Overlay Analysis");self.resize(950,700)
        self.files=[];self.rules={};self.fuzzy={};self.saved={};self.windows=[];self.constraint=None;self.cmask=None;self.outpath=None;self.result=None;self.scores=None;self.basew=None
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(lambda:self.run_overlay(self.slider.value()))
        outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();l=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc)
        wt=("<br><b>MCDM Weights from Part 1:</b> "+", ".join(f"{n}: {w*100:.2f}%" for n,w in zip(self.cnames,self.cweights))) if weights is not None else "<br><b>Direct Mode:</b> Put Weight (%) for each raster."
        l.addWidget(QLabel("<b>1</b> Upload <b>2</b> Reclassify <b>3</b> Weight <b>4</b> Constraint <b>5</b> Map. Use projected CRS for accurate area."+wt))
        r=QHBoxLayout()
        for txt,fn in[("1. Upload Raster Files",self.upload),("Save Project",self.save_proj),("Load Project",self.load_proj)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);self.table=QTableWidget();self.table.setMinimumHeight(200);l.addWidget(self.table)
        r=QHBoxLayout()
        for txt,fn in[("2. Reclassify Selected Raster",self.reclass),("Remove Selected Raster",self.remove)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r)
        r=QHBoxLayout();b=QPushButton("4. Upload Constraint Mask");b.clicked.connect(self.up_constraint)
        b2=QPushButton("Clear Constraint");b2.clicked.connect(self.clear_constraint)
        self.cmode=QComboBox();self.cmode.addItems(["Value > 0 Restricted","Value = Restricted Value"])
        self.cval=QDoubleSpinBox();self.cval.setRange(-9999,9999);self.cval.setValue(1);self.clab=QLabel("Constraint: none.")
        for w in[b,b2,self.cmode,QLabel("Value:"),self.cval,self.clab]:r.addWidget(w)
        l.addLayout(r);self.tot=QLabel("Total Weight: 0%");l.addWidget(self.tot)
        r=QHBoxLayout();self.outname=QLineEdit("Suitability Map");b=QPushButton("5. Create Overlay Map");b.clicked.connect(lambda:self.run_overlay(0))
        b2=QPushButton("Export Map (GeoTIFF)");b2.clicked.connect(self.exp_map)
        r.addWidget(QLabel("Map Name:"));r.addWidget(self.outname);r.addWidget(b);r.addWidget(b2);l.addLayout(r)
        r=QHBoxLayout()
        for txt,fn in[("View Data & Chart",self.view_data),("Export Data (CSV)",self.exp_data),("Open Validation",self.open_val)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);r=QHBoxLayout();self.unc=QComboBox();self.unc.addItems(["Monte Carlo","Latin Hypercube Sampling","Bootstrap Uncertainty"])
        self.sims=QSpinBox();self.sims.setRange(10,2000);self.sims.setValue(200);self.var=QSpinBox();self.var.setRange(1,50);self.var.setValue(20)
        self.scoreunc=QCheckBox("Also vary scores");self.scoreunc.setChecked(True);b=QPushButton("Run Uncertainty Analysis");b.clicked.connect(self.run_unc)
        for w in[QLabel("<b>Uncertainty:</b>"),self.unc,QLabel("Simulations:"),self.sims,QLabel("Variation:"),self.var,self.scoreunc,b]:r.addWidget(w)
        l.addLayout(r);r=QHBoxLayout();self.sens=QComboBox();self.slider=QSlider(Qt.Horizontal);self.slider.setRange(-25,25);self.slider.setTickInterval(5);self.slider.setTickPosition(QSlider.TicksBelow)
        self.slab=QLabel("0%");self.slider.valueChanged.connect(self.instant)
        r.addWidget(QLabel("<b>Sensitivity:</b>"));r.addWidget(self.sens);r.addWidget(QLabel("-25%"));r.addWidget(self.slider);r.addWidget(QLabel("+25%"));r.addWidget(self.slab);l.addLayout(r)
        self.status=QLabel("Status: Upload rasters.");self.status.setWordWrap(True);l.addWidget(self.status);self.refresh();style(self)
    @staticmethod
    def info(p):
        ds=gdal.Open(p);gt=ds.GetGeoTransform();return ds.RasterXSize,ds.RasterYSize,abs(gt[1]),abs(gt[5])
    @staticmethod
    def values(p):
        ds=gdal.Open(p);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
        if nd is not None:a[a==nd]=np.nan
        v=a[np.isfinite(a)];return v[np.linspace(0,len(v)-1,20000).astype(int)] if len(v)>20000 else v
    def matched(self,p):
        if self.cweights is None:return None
        fn=os.path.basename(p).lower()
        for n,w in zip(self.cnames,self.cweights):
            if n.lower() in fn:return float(w)*100
        return None
    def upload(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Select Rasters","","Raster Files (*.tif *.tiff *.img *.asc);;All Files (*)")
        for p in paths:
            if p not in self.files:self.files.append(p);self.rules[p]=self.default_rules(p);self.fuzzy[p]=None
        self.saved={};un=[]
        for p in self.files:
            w=self.matched(p)
            if w is not None:self.saved[p]=f"{w:.2f}"
            elif self.cweights is not None:un.append(os.path.basename(p))
        self.table.setRowCount(0);self.refresh()
        if un:QMessageBox.warning(self,"Weight Matching","Name not matched, equal weight used:\n"+"\n".join(un))
    def default_rules(self,p):
        v=self.values(p);u=np.unique(v)
        if len(u)<=20:return[(float(x),float(x),i+1) for i,x in enumerate(u)]
        lo,hi=float(v.min()),float(v.max());step=(hi-lo)/5 if hi>lo else 1;return[(lo+i*step,lo+(i+1)*step,i+1) for i in range(5)]
    def refresh(self):
        for i in range(min(self.table.rowCount(),len(self.files))):
            if self.table.item(i,3):
                try:self.saved[self.files[i]]=str(float(self.table.item(i,3).text()))
                               except Exception:self.saved[self.files[i]]=self.saved.get(self.files[i],"0")
        self.table.setColumnCount(5);self.table.setHorizontalHeaderLabels(["Raster File","Cell Size","Size","3. Weight (%)","Reclassification"])
        if not self.files:
            self.table.setRowCount(1);it=QTableWidgetItem("No raster uploaded yet.");it.setFlags(it.flags()&~Qt.ItemIsEditable)
            self.table.setItem(0,0,it);self.table.setSpan(0,0,1,5);self.tot.setText("Total Weight: 0%");return
        self.table.setSpan(0,0,1,1);self.table.setRowCount(len(self.files));ref=self.info(self.files[0]);rp=gdal.Open(self.files[0]).GetProjection();eq=0
        for i,p in enumerate(self.files):
            cols,rows,cx,cy=self.info(p);same=(cols,rows)==(ref[0],ref[1]) and abs(cx-ref[2])<1e-9 and gdal.Open(p).GetProjection()==rp;eq+=same
            self.table.setItem(i,0,QTableWidgetItem(os.path.basename(p)))
            self.table.setItem(i,1,QTableWidgetItem(f"{cx:.6f} x {cy:.6f} ({'Equal' if same else 'Will align'})"))
            self.table.setItem(i,2,QTableWidgetItem(f"{cols} x {rows}"))
            self.table.setItem(i,3,QTableWidgetItem(self.saved.get(p,f"{100/len(self.files):.1f}")))
            txt=f"Fuzzy {self.fuzzy[p]['type']}" if self.fuzzy.get(p) else "; ".join(f"{a:.2f}-{b:.2f}:{s:g}" for a,b,s in self.rules[p])
            it=QTableWidgetItem(txt);it.setFlags(it.flags()&~Qt.ItemIsEditable);self.table.setItem(i,4,it)
        self.table.resizeColumnsToContents();self.sens.clear();self.sens.addItems([os.path.basename(p) for p in self.files]);self.update_total()
        self.status.setText(f"Status: {len(self.files)} raster(s), {eq} equal.")
    def update_total(self):
        t=0
        for i in range(min(self.table.rowCount(),len(self.files))):
            try:t+=float(self.table.item(i,3).text())
                        except Exception:t+=0
        self.tot.setText(f"Total Weight: {t:.1f}% (normalized to 100%)")
    def reclass(self):
        r=self.table.currentRow()
        if r<0 or r>=len(self.files):QMessageBox.warning(self,"Reclassify","Select raster first.");return
        p=self.files[r];w=ReclassifyWindow(os.path.basename(p),self.rules[p],self.values(p),self.fuzzy.get(p),self)
        if w.exec_():
            try:self.rules[p]=w.get_rules();self.fuzzy[p]=w.get_fuzzy();self.refresh()
            except Exception as e:QMessageBox.warning(self,"Error",str(e))
    def remove(self):
        r=self.table.currentRow()
        if 0<=r<len(self.files):
            p=self.files.pop(r);self.rules.pop(p,None);self.fuzzy.pop(p,None);self.saved={};self.table.setRowCount(0);self.refresh()
    def up_constraint(self):
        p,_=QFileDialog.getOpenFileName(self,"Select Constraint","","Raster Files (*.tif *.tiff *.img *.asc);;All Files (*)")
        if p:self.constraint=p;self.clab.setText("Constraint: "+os.path.basename(p))
    def clear_constraint(self):self.constraint=None;self.cmask=None;self.clab.setText("Constraint: none.")
    def aligned(self,p,ref):
        ds=gdal.Open(p)
        if (ds.RasterXSize,ds.RasterYSize)==(ref.RasterXSize,ref.RasterYSize) and ds.GetGeoTransform()==ref.GetGeoTransform() and ds.GetProjection()==ref.GetProjection():return ds
        gt=ref.GetGeoTransform();bounds=(gt[0],gt[3]+gt[5]*ref.RasterYSize,gt[0]+gt[1]*ref.RasterXSize,gt[3])
        return gdal.Warp("",ds,format="MEM",outputBounds=bounds,width=ref.RasterXSize,height=ref.RasterYSize,dstSRS=ref.GetProjection(),resampleAlg="near",dstNodata=np.nan)
    @staticmethod
    def reclass_array(a,rules):
        rules=sorted(rules);score=np.zeros(a.shape,np.float32);done=np.zeros(a.shape,bool)
        for lo,hi,v in rules:
            mask=(a==lo) if lo==hi else((a>=lo)&(a<=hi));score[mask]=v;done|=mask
        rem=np.isfinite(a)&~done
        if np.any(rem):
            cen=np.array([(lo+hi)/2 for lo,hi,_ in rules]);vals=np.array([v for _,_,v in rules],float)
            score[rem]=vals[np.argmin(np.abs(a[rem][:,None]-cen[None,:]),1)]
        return score
    def prepare(self):
        if not self.files:raise ValueError("Upload at least one raster.")
        self.ref=gdal.Open(self.files[0]);scores=[];weights=[];self.valid=None
        for i,p in enumerate(self.files):
            ds=self.aligned(p,self.ref);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
            if nd is not None:a[a==nd]=np.nan
            v=np.isfinite(a);self.valid=v if self.valid is None else self.valid&v
            if self.fuzzy.get(p):
                f=self.fuzzy[p];score=(1+4*fuzzy_mem(a,f["type"],f["direction"],f["low"],f["high"])).astype(np.float32)
            else:score=self.reclass_array(a,self.rules[p])
            scores.append(score);w=float(self.table.item(i,3).text())
            if w<0:raise ValueError("Weight cannot be negative.")
            weights.append(w)
        weights=np.array(weights,float)
        if weights.sum()<=0:raise ValueError("Total weight must be > 0.")
        self.scores=scores;self.basew=weights/weights.sum();self.sens.clear();self.sens.addItems([os.path.basename(p) for p in self.files])
        self.cmask=np.zeros(scores[0].shape,bool)
        if self.constraint:
            ds=self.aligned(self.constraint,self.ref);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
            if nd is not None:a[a==nd]=np.nan
            self.cmask=np.isfinite(a)&(a==self.cval.value()) if self.cmode.currentText().startswith("Value =") else np.isfinite(a)&(a>0)
    def weighted(self,w,factors=None):
        out=np.zeros(self.scores[0].shape,np.float32)
        for r in range(0,out.shape[0],512):
            part=np.zeros((min(512,out.shape[0]-r),out.shape[1]),np.float32)
            for k,(a,ww) in enumerate(zip(self.scores,w)):
                v=np.clip(a[r:r+512]*factors[k],1,5) if factors is not None else a[r:r+512];part+=v*ww
            out[r:r+512]=part
        out[~self.valid]=0
        if self.cmask is not None:out[self.cmask]=0
        return out
    def run_overlay(self,change):
        try:
            self.update_total();prog=QProgressDialog("Creating map...","Cancel",0,100,self);prog.setWindowModality(Qt.WindowModal);prog.setValue(10);QApplication.processEvents()
            if change==0 or self.scores is None:self.prepare()
            prog.setValue(60);QApplication.processEvents();w=self.basew.copy()
            if change!=0 and len(w)>1:
                f=self.sens.currentIndex();w[f]=self.basew[f]*(1+change/100);o=[j for j in range(len(w)) if j!=f]
                for j in o:w[j]=self.basew[j]/self.basew[o].sum()*(1-w[f])
            self.result=self.weighted(w);self.outpath=self.add_layer(self.result,self.outname.text().strip() or "Suitability Map",True);prog.setValue(100)
            valid=self.result[self.result>0];self.status.setText(f"Status: Map updated ({change:+d}%). High+Very High: {np.sum(self.result>3)/valid.size*100:.2f}%.")
        except Exception as e:QMessageBox.warning(self,"Overlay Error",str(e))
    def run_unc(self):
        try:
            self.prepare();sims=self.sims.value();var=self.var.value()/100;method=self.unc.currentText();rng=np.random.default_rng(42);shape=self.scores[0].shape
            sm=np.zeros(shape);sq=np.zeros(shape);hi=np.zeros(shape);lhs=np.zeros((sims,len(self.basew)))
            if method=="Latin Hypercube Sampling":
                for j in range(len(self.basew)):lhs[:,j]=(rng.permutation(sims)+rng.random(sims))/sims
            prog=QProgressDialog("Running "+method,"Cancel",0,sims,self);prog.setWindowModality(Qt.WindowModal);done=0
            for s in range(sims):
                if prog.wasCanceled():break
                if method=="Monte Carlo":w=self.basew*np.clip(rng.normal(1,var,len(self.basew)),.05,None)
                elif method=="Latin Hypercube Sampling":w=self.basew*(1-var+2*var*lhs[s])
                else:w=rng.dirichlet(self.basew*max(5,int(100*(1-var)))+.1)
                w=w/w.sum();fac=np.clip(rng.normal(1,var/2,len(self.basew)),.5,1.5) if self.scoreunc.isChecked() else None
                r=self.weighted(w,fac);sm+=r;sq+=r.astype(float)**2;hi+=(r>3);done+=1;prog.setValue(done)
                if done%5==0:QApplication.processEvents()
            if not done:return
            for a,name,disc in[((sm/done).astype(np.float32),method+" Mean",True),(np.sqrt(np.maximum(sq/done-(sm/done)**2,0)).astype(np.float32),method+" SD",False),((hi/done*100).astype(np.float32),method+" Probability High (%)",False)]:
                a[~self.valid]=0
                if self.cmask is not None:a[self.cmask]=0
                self.add_layer(a,name,disc)
            self.status.setText(f"Status: {method} complete, {done} simulations.")
        except Exception as e:QMessageBox.warning(self,"Uncertainty Error",str(e))
    def rows(self):
        if self.result is None:raise ValueError("Create map first.")
        gt=self.ref.GetGeoTransform();cx,cy=abs(gt[1]),abs(gt[5]);srs=osr.SpatialReference(wkt=self.ref.GetProjection())
        if srs.IsGeographic():
            lats=gt[3]+gt[5]*(np.arange(self.ref.RasterYSize)+.5);areas=np.abs(cx*111320*np.cos(np.radians(lats))*cy*110540)/1e6
        else:areas=np.full(self.ref.RasterYSize,abs(cx*cy)/1e6)
        out=[];total=0
        for i in range(5):
            mask=(self.result>i)&(self.result<=i+1);area=float(np.sum(mask.sum(1)*areas));total+=area;out.append([i+1,LABELS[i],int(np.sum(mask)),round(area,4),0])
        for r in out:r[4]=round(r[3]/total*100,2) if total else 0
        out.append(["Total","",int(np.sum(self.result>0)),round(total,4),100]);return out
    def view_data(self):
        try:w=ResultWindow(self.rows()[:-1],self);self.windows.append(w);w.show()
        except Exception as e:QMessageBox.warning(self,"Data Error",str(e))
    def exp_data(self):
        try:
            rows=self.rows();p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
            if p:
                with open(p,"w",newline="",encoding="utf-8") as f:
                    w=csv.writer(f);w.writerow(["Class","Suitability","Pixel Count","Area (km2)","Area (%)"]);w.writerows(rows)
        except Exception as e:QMessageBox.warning(self,"Export Error",str(e))
    def open_val(self):
        if self.result is None:QMessageBox.warning(self,"Validation","Create map first.");return
        w=ValidationWindow(self.result,self.ref.GetGeoTransform(),self.ref.GetProjection(),self);self.windows.append(w);w.show()
    def save_proj(self):
        try:
            if not self.files:raise ValueError("Upload rasters first.")
            self.refresh();p,_=QFileDialog.getSaveFileName(self,"Save","","GeoMCDM Project (*.geomcdm.json)")
            if p:
                with open(p,"w",encoding="utf-8") as f:json.dump({"files":self.files,"rules":{x:self.rules[x] for x in self.files},"fuzzy":{x:self.fuzzy.get(x) for x in self.files},"weights":self.saved,"constraint":self.constraint,"cmode":self.cmode.currentText(),"cval":self.cval.value(),"outname":self.outname.text()},f,indent=2)
        except Exception as e:QMessageBox.warning(self,"Save Error",str(e))
    def load_proj(self):
        try:
            p,_=QFileDialog.getOpenFileName(self,"Load","","GeoMCDM Project (*.geomcdm.json);;JSON (*.json)")
            if not p:return
            with open(p,encoding="utf-8") as f:pr=json.load(f)
            self.files=[x for x in pr["files"] if os.path.exists(x)];self.rules={x:[tuple(r) for r in pr["rules"][x]] for x in self.files}
            self.fuzzy={x:pr.get("fuzzy",{}).get(x) for x in self.files};self.saved=pr.get("weights",{});self.constraint=pr.get("constraint")
            self.cmode.setCurrentText(pr.get("cmode","Value > 0 Restricted"));self.cval.setValue(pr.get("cval",1));self.outname.setText(pr.get("outname","Suitability Map"))
            if self.constraint and os.path.exists(self.constraint):self.clab.setText("Constraint: "+os.path.basename(self.constraint))
            else:self.clear_constraint()
            self.table.setRowCount(0);self.refresh()
        except Exception as e:QMessageBox.warning(self,"Load Error",str(e))
    def add_layer(self,result,name,discrete=True):
        p=os.path.join(tempfile.gettempdir(),f"geomcdm_{int(time.time()*1000)}.tif")
        out=gdal.GetDriverByName("GTiff").Create(p,result.shape[1],result.shape[0],1,gdal.GDT_Float32)
        out.SetGeoTransform(self.ref.GetGeoTransform());out.SetProjection(self.ref.GetProjection())
        band=out.GetRasterBand(1);a=result.copy();a[a<=0]=-9999;band.WriteArray(a);band.SetNoDataValue(-9999);band.FlushCache();out=None
        for lyr in list(QgsProject.instance().mapLayers().values()):
            if lyr.name()==name:QgsProject.instance().removeMapLayer(lyr.id())
        layer=QgsRasterLayer(p,name)
        if not layer.isValid():raise ValueError("Layer could not be created.")
        QgsProject.instance().addMapLayer(layer)
        if discrete:
            items=[QgsColorRampShader.ColorRampItem(i+1,QColor(COLOURS[i]),LABELS[i]) for i in range(5)]
            sh=QgsRasterShader();ramp=QgsColorRampShader();ramp.setColorRampType(QgsColorRampShader.Discrete);ramp.setColorRampItemList(items);sh.setRasterShaderFunction(ramp)
            layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(),1,sh));layer.triggerRepaint()
        return p
    def instant(self,v):
        v=int(round(v/5)*5)
        if v!=self.slider.value():self.slider.blockSignals(True);self.slider.setValue(v);self.slider.blockSignals(False)
        self.slab.setText(f"{v:+d}%")
        if self.scores is not None:self.timer.start(500)
    def exp_map(self):
        if not self.outpath:QMessageBox.warning(self,"Export","Create map first.");return
        p,_=QFileDialog.getSaveFileName(self,"Save Map","","GeoTIFF (*.tif)")
        if p:
            ds=gdal.Open(self.outpath);gdal.GetDriverByName("GTiff").CreateCopy(p,ds);ds=None

class WeightResultWindow(QDialog):
    def __init__(self,tech,names,weights,extra,parent=None):
        super().__init__(parent);self.tech=tech;self.names=names;self.weights=weights;self.windows=[]
        self.setWindowTitle(tech+" - Weight Result");self.resize(700,520);l=QVBoxLayout(self)
        l.addWidget(QLabel(f"<b>{tech} Complete</b><br>{extra}"));o=np.argsort(-weights)
        self.rows=[[r+1,names[i],f"{weights[i]:.4f}",f"{weights[i]*100:.2f}%"] for r,i in enumerate(o)]
        t=QTableWidget(len(self.rows),4);t.setHorizontalHeaderLabels(["Rank","Criterion","Weight","Weight (%)"])
        for i,r in enumerate(self.rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        t.resizeColumnsToContents();l.addWidget(t);r=QHBoxLayout()
        for txt,fn in[("View Weight Chart",self.chart),("Export Weight Table (CSV)",self.exp)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);b=QPushButton("Proceed to Overlay Analysis");b.clicked.connect(self.overlay);l.addWidget(b);style(self)
    def chart(self):w=ChartWindow(self.tech,self.names,self.weights,self);self.windows.append(w);w.show()
    def exp(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Rank","Criterion","Weight","Weight (%)"]);w.writerows(self.rows)
    def overlay(self):w=OverlayWindow(self.names,self.weights,self);self.windows.append(w);w.show()

class GeoMCDMProDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle("GeoMCDM Pro");self.resize(950,650);self.windows=[];self.names=[]
        outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();l=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc)
        l.addWidget(QLabel("<b>GeoMCDM Pro: 43 MCDM Techniques, Overlay and Validation.</b>"))
        top=QHBoxLayout()
        for txt,fn in[("Part 1: MCDM Weight Calculation",self.focus1),("Part 2: Overlay Analysis (Direct Use)",self.open_overlay),("Part 3: Model Validation",self.open_val)]:
            b=QPushButton(txt);b.clicked.connect(fn);top.addWidget(b)
        l.addLayout(top);r=QHBoxLayout()
        for txt,fn in[("Save Weight Project",self.save_proj),("Load Weight Project",self.load_proj)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);l.addWidget(QLabel("<b>Criteria Names (separated by commas)</b>"))
        self.txt=QLineEdit("Slope,Rainfall,Soil,LULC,DEM,Topography");l.addWidget(self.txt)
        l.addWidget(QLabel("<b>Select MCDM Technique (43 Techniques)</b>"));r=QHBoxLayout()
        self.type_combo=QComboBox();self.type_combo.addItems(list(GROUPS.keys()));self.combo=QComboBox();self.combo.setMaxVisibleItems(12)
        self.type_combo.currentTextChanged.connect(self.update_list);self.combo.currentTextChanged.connect(self.create_input)
        r.addWidget(QLabel("Technique Type:"));r.addWidget(self.type_combo);r.addWidget(QLabel("Technique:"));r.addWidget(self.combo);l.addLayout(r)
        self.info=QLabel();self.info.setWordWrap(True);l.addWidget(self.info)
        b=QPushButton("Create Input Table");b.clicked.connect(self.create_input);l.addWidget(b)
        self.table=QTableWidget();self.table.setMinimumHeight(220);l.addWidget(self.table);r=QHBoxLayout()
        for txt,fn in[("Calculate Weight",self.calculate),("Sensitivity Analysis",self.sensitivity)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);self.update_list();style(self)
    def focus1(self):self.txt.setFocus();self.txt.selectAll()
    def open_overlay(self):w=OverlayWindow(None,None,self);self.windows.append(w);w.show()
    def open_val(self):w=ValidationWindow(None,None,None,self);self.windows.append(w);w.show()
    def tech_type(self,t):
        for g,items in GROUPS.items():
            if t in items:return g
        return list(GROUPS.keys())[0]
    def update_list(self):
        self.combo.blockSignals(True);self.combo.clear();self.combo.addItems(GROUPS[self.type_combo.currentText()]);self.combo.blockSignals(False);self.create_input()
    def save_proj(self):
        try:
            p,_=QFileDialog.getSaveFileName(self,"Save","","GeoMCDM Project (*.geomcdm.json)")
            if not p:return
            vals=[[self.table.item(i,j).text() if self.table.item(i,j) else "" for j in range(self.table.columnCount())] for i in range(self.table.rowCount())]
            with open(p,"w",encoding="utf-8") as f:json.dump({"criteria":self.txt.text(),"technique":self.combo.currentText(),"values":vals},f,indent=2)
        except Exception as e:QMessageBox.warning(self,"Save Error",str(e))
    def load_proj(self):
        try:
            p,_=QFileDialog.getOpenFileName(self,"Load","","GeoMCDM Project (*.geomcdm.json);;JSON (*.json)")
            if not p:return
            with open(p,encoding="utf-8") as f:pr=json.load(f)
            self.txt.setText(pr["criteria"]);self.type_combo.setCurrentText(self.tech_type(pr["technique"]));self.combo.setCurrentText(pr["technique"]);self.create_input()
            for i,row in enumerate(pr.get("values",[])):
                for j,v in enumerate(row):
                    if i<self.table.rowCount() and j<self.table.columnCount():self.table.setItem(i,j,QTableWidgetItem(str(v)))
        except Exception as e:QMessageBox.warning(self,"Load Error",str(e))
    def setup(self):
        t=self.combo.currentText();self.names=[x.strip() for x in self.txt.text().split(",") if x.strip()];n=len(self.names)
        if n<2:raise ValueError("Enter at least 2 criteria.")
        if len(set(x.lower() for x in self.names))!=n:raise ValueError("Duplicate criterion names not allowed.")
        self.info.setText(f"<b>{t}</b> [{self.tech_type(t)}]<br><b>Methodology:</b> {METHOD.get(t,'')}")
        if t in["AHP","Fuzzy AHP","ANP","Eigenvector Method","LLSM","Thurstone Pairwise"]:
            return self.names,[[1]*n for _ in range(n)]
        if t=="DEMATEL":return self.names,[[0 if i==j else 1 for j in range(n)] for i in range(n)]
        if t=="MIF":return["Major Influence","Minor Influence"],[[2,1] for _ in range(n)]
        if t in["SWARA","PIPRECIA","DIBR Method"]:return["Rank","Comparative Importance"],[[i+1,0 if i==0 else .2] for i in range(n)]
        if t=="FUCOM":return["Rank","Comparative Priority (Phi)"],[[i+1,1 if i==0 else 1.2] for i in range(n)]
        if t=="LBWA":return["Level","Influence Value"],[[1,.5] for _ in range(n)]
        if t in["ROC","Rank Sum","Rank Reciprocal","Rank Exponent","OPA Method","RANCOM Method"]:return["Rank"],[[i+1] for i in range(n)]
        if t=="Point Allocation":return["Allocated Points"],[[round(100/n,1)] for _ in range(n)]
        if t in GROUPS["Objective Techniques (Data Based)"]:
            return["Alternative 1","Alternative 2","Alternative 3","Alternative 4","Alternative 5"],[[10+i*3,12+i*2,15+i*4,11+i,14+i*3] for i in range(n)]
        return["Importance Score"],[[100-i*10] for i in range(n)]
    def create_input(self):
        try:cols,data=self.setup()
        except Exception as e:QMessageBox.warning(self,"Input Error",str(e));return
        self.table.setRowCount(len(self.names));self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols);self.table.setVerticalHeaderLabels(self.names)
        for i in range(len(self.names)):
            for j in range(len(cols)):self.table.setItem(i,j,QTableWidgetItem(str(data[i][j])))
    def cell(self,i,j):
        it=self.table.item(i,j)
        if not it or not it.text().strip():raise ValueError(f"Empty value row {i+1} column {j+1}.")
        v=float(it.text())
        if not np.isfinite(v):raise ValueError("Value must be finite.")
        return v
    def matrix(self):
        n=len(self.names);m=np.ones((n,n))
        for i in range(n):
            for j in range(n):
                if i<j:
                    v=self.cell(i,j)
                    if v<=0 or v>9:raise ValueError("Pairwise value must be >0 and maximum 9.")
                    m[i,j]=v;m[j,i]=1/v
        return m
    def column(self,j):return np.array([self.cell(i,j) for i in range(len(self.names))],float)
    def ranks(self,r):
        if sorted(r.astype(int).tolist())!=list(range(1,len(self.names)+1)):raise ValueError("Ranks must be 1 to n, each once.")
    def calculate_weights(self):
        t=self.combo.currentText();n=len(self.names);extra=self.tech_type(t)
        if t in["AHP","Eigenvector Method"]:
            m=self.matrix();vals,vecs=np.linalg.eig(m);w=norm(vecs[:,vals.argmax()].real)
            if t=="AHP":
                ci=(max(vals.real)-n)/(n-1) if n>1 else 0;ri={3:.58,4:.9,5:1.12,6:1.24,7:1.32,8:1.41,9:1.45,10:1.49}.get(n,1.49);cr=ci/ri
                extra+=f" | Consistency Ratio = {cr:.3f} ({'Acceptable' if cr<.1 else 'Not Acceptable'})"
        elif t=="LLSM":w=norm(np.exp(np.mean(np.log(self.matrix()),1)))
        elif t=="Thurstone Pairwise":
            m=self.matrix();w=norm(np.mean(m/m.sum(0),1))
        elif t=="DEMATEL":
            m=np.array([[self.cell(i,j) for j in range(n)] for i in range(n)],float)
            if np.any(m<0) or np.any(m>4):raise ValueError("DEMATEL value must be 0 to 4.")
            np.fill_diagonal(m,0);scale=max(m.sum(1).max(),m.sum(0).max())
            if scale==0:raise ValueError("Influence cannot be all zero.")
            nm=m/scale;total=nm@np.linalg.inv(np.eye(n)-nm+1e-9*np.eye(n))
            w=norm(total.sum(1)+total.sum(0));rel=total.sum(1)-total.sum(0)
            extra+=" | Cause group: "+", ".join(self.names[i] for i in range(n) if rel[i]>=0)
        elif t=="Fuzzy AHP":
            m=self.matrix();fz=np.zeros((n,n,3))
            for i in range(n):
                for j in range(n):
                    v=m[i,j];fz[i,j]=[max(v-1,1/9),v,min(v+1,9)] if v>=1 else[1/min(1/v+1,9),v,1/max(1/v-1,1)]
            rs=fz.sum(1);tot=rs.sum(0);ext=np.column_stack([rs[:,0]/tot[2],rs[:,1]/tot[1],rs[:,2]/tot[0]]);deg=np.ones(n)
            for i in range(n):
                for j in range(n):
                    if i!=j:
                        l1,m1,u1=ext[i];l2,m2,u2=ext[j];deg[i]=min(deg[i],1 if m1>=m2 else 0 if l2>=u1 else(l2-u1)/((m1-u1)-(m2-l2)))
            w=norm(deg if deg.sum() else ext[:,1])
        elif t=="MIF":
            a,b=self.column(0),self.column(1)
            if np.any(a<0) or np.any(b<0):raise ValueError("Influence cannot be negative.")
            w=norm(a+b*.5)
        elif t in["SWARA","PIPRECIA","FUCOM","DIBR Method"]:
            rank,val=self.column(0),self.column(1);self.ranks(rank);o=np.argsort(rank);q=np.ones(n)
            for k in range(1,n):
                if t in["SWARA","DIBR Method"]:q[o[k]]=q[o[k-1]]/(1+val[o[k]])
                elif t=="PIPRECIA":
                    if val[o[k]]>=2:raise ValueError("PIPRECIA value must be <2.")
                    q[o[k]]=q[o[k-1]]/(2-val[o[k]])
                else:
                    if val[o[k]]<=0:raise ValueError("Phi must be positive.")
                    q[o[k]]=q[o[k-1]]/val[o[k]]
            w=norm(q)
        elif t=="LBWA":
            level,inf=self.column(0),self.column(1)
            if np.any(level<1) or np.any(inf<0) or np.any(inf>1):raise ValueError("Level >=1, Influence 0-1.")
            w=norm(int(level.max())/(level+inf))
        elif t=="ANP":
            m=self.matrix();sup=m/m.sum(0);weighted=sup*(np.ones(n)/n)[None,:];weighted=weighted/weighted.sum(0,keepdims=True);limit=np.eye(n)
            for _ in range(200):
                new=weighted@limit
                if np.allclose(new,limit,atol=1e-10):limit=new;break
                limit=new
            w=norm(limit.mean(1));extra+=" | Limit supermatrix"
        elif t in GROUPS["Objective Techniques (Data Based)"]:
            d=np.array([[self.cell(i,j) for j in range(5)] for i in range(n)],float)
            if np.any(d<=0):raise ValueError("Objective data must be positive.")
            w=objective(t,d)
        elif t=="ROC":
            r=self.column(0);self.ranks(r);w=norm([np.sum(1/np.arange(int(x),n+1))/n for x in r])
        elif t=="Rank Sum":
            r=self.column(0);self.ranks(r);w=norm(n-r+1)
        elif t=="Rank Reciprocal":
            r=self.column(0);self.ranks(r);w=norm(1/r)
        elif t=="Rank Exponent":
            r=self.column(0);self.ranks(r);w=norm((n-r+1)**2)
        elif t=="OPA Method":
            r=self.column(0);self.ranks(r);w=norm(1/(r*np.sum(1/r)))
        elif t=="RANCOM Method":
            r=self.column(0);self.ranks(r);score=np.zeros(n)
            for i in range(n):
                for j in range(n):score[i]+=1 if r[i]<r[j] else .5 if r[i]==r[j] else 0
            w=norm(score)
        elif t=="Point Allocation":
            p=self.column(0)
            if np.any(p<0):raise ValueError("Points cannot be negative.")
            extra+=f" | Total points = {p.sum():.1f}";w=norm(p)
        elif t=="LMAW Method":
            s=self.column(0)
            if np.any(s<=0):raise ValueError("Score must be positive.")
            w=norm(np.log(s+1))
        else:
            s=self.column(0)
            if np.any(s<0):raise ValueError("Score cannot be negative.")
            w=norm(s)
        return w,extra
    def calculate(self):
        try:
            w,extra=self.calculate_weights();win=WeightResultWindow(self.combo.currentText(),self.names,w,extra,self);self.windows.append(win);win.show()
        except Exception as e:QMessageBox.warning(self,"Calculation Error",str(e))
    def sensitivity(self):
        try:
            w,_=self.calculate_weights();changes=[-25,-20,-15,-10,-5,0,5,10,15,20,25]
            rows=[[name,f"{w[i]*100:.2f}%"]+[f"{w[i]*(1+c/100)*100:.2f}%" for c in changes] for i,name in enumerate(self.names)]
            tw=TableWindow("Sensitivity Analysis",["Criterion","Base"]+[f"{c:+d}%" for c in changes],rows,self)
            sw=SensitivityWindow(self.combo.currentText(),self.names,w,self);self.windows +=[tw,sw];tw.show();sw.show()
        except Exception as e:QMessageBox.warning(self,"Sensitivity Error",str(e))

geomcdm_dialog=GeoMCDMProDialog()
geomcdm_dialog.show()
