import os,csv,json,tempfile,time,math,copy,numpy as np
from qgis.PyQt.QtWidgets import (QApplication,QCheckBox,QComboBox,QDialog,QDoubleSpinBox,QFileDialog,QHBoxLayout,QLabel,QLineEdit,QMessageBox,QProgressDialog,QPushButton,QScrollArea,QSlider,QSpinBox,QTableWidget,QTableWidgetItem,QVBoxLayout,QWidget)
from qgis.PyQt.QtCore import Qt,QTimer
from qgis.PyQt.QtGui import QColor
from qgis.core import QgsProject,QgsRasterLayer,QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsColorRampShader,QgsRasterShader,QgsSingleBandPseudoColorRenderer
from osgeo import gdal,osr,ogr
try:
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
except Exception:
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
STYLE="""
QDialog{background:#f3f8f7;font-family:'Segoe UI',Arial,sans-serif}
QWidget{background:#f3f8f7}
QLabel{color:#2c4a4a;font-size:12px;background:transparent}
QLabel[role='title']{background:#cdeee4;color:#0b4f3a;font-size:17px;font-weight:bold;padding:12px 14px;border:1px solid #a9dccb;border-radius:10px}
QLabel[role='subtitle']{background:#ffffff;color:#4a6b6b;font-size:12px;padding:9px 12px;border:1px solid #d9ebe6;border-radius:10px}
QPushButton{background:#ffffff;color:#14524a;border:1px solid #bfe0d6;border-radius:8px;padding:8px 13px;font-weight:600;font-size:12px}
QPushButton:hover{background:#e6f5f0;border-color:#8fd0bb}
QPushButton:pressed{background:#d2eee4}
QPushButton[kind='primary']{background:#35b58a;color:white;border:1px solid #35b58a}
QPushButton[kind='primary']:hover{background:#2aa37a}
QPushButton[kind='primary']:pressed{background:#218a67}
QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox{background:white;color:#14524a;border:1px solid #bfe0d6;border-radius:7px;padding:6px 8px;font-size:12px;selection-background-color:#35b58a}
QComboBox:focus,QLineEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus{border:2px solid #35b58a}
QComboBox::drop-down{border:none;width:22px}
QTableWidget{background:white;color:#14524a;border:1px solid #d9ebe6;border-radius:10px;gridline-color:#e8f3f0;alternate-background-color:#f2faf7;font-size:12px}
QTableWidget::item{padding:5px}
QTableWidget::item:selected{background:#35b58a;color:white}
QHeaderView::section{background:#d9f2e9;color:#0b4f3a;padding:7px;border:none;font-weight:bold;font-size:12px}
QScrollArea{border:none;background:#f3f8f7}
QSlider::groove:horizontal{height:6px;background:#cfe8df;border-radius:3px}
QSlider::handle:horizontal{background:#35b58a;width:18px;height:18px;margin:-6px 0;border-radius:9px}
QSlider::sub-page:horizontal{background:#35b58a;border-radius:3px}
QCheckBox{color:#2c4a4a;font-size:12px}
"""
def title_label(text):
    lab=QLabel(text);lab.setProperty("role","title");return lab
def subtitle_label(text):
    lab=QLabel(text);lab.setProperty("role","subtitle");lab.setWordWrap(True);return lab
def style(d):
    d.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.WindowMinimizeButtonHint|Qt.WindowType.WindowMaximizeButtonHint|Qt.WindowType.WindowCloseButtonHint);d.setStyleSheet(STYLE)
    for t in d.findChildren(QTableWidget):t.setAlternatingRowColors(True)
    for b in d.findChildren(QPushButton):
        t=b.text();b.setProperty("kind","primary" if any(x in t for x in ["Upload","Create","Calculate","Run","Proceed","Generate","Update","Apply","Save","Overlay","Validation","Reclassify","View","Open","Export","Undo"]) else "secondary");b.style().unpolish(b);b.style().polish(b)
def trapz(y,x):return float(np.trapezoid(y,x)) if hasattr(np,"trapezoid") else float(np.trapz(y,x))
def auc_score(s,ob):
    order=np.argsort(s);ranks=np.empty(len(s),float);ranks[order]=np.arange(1,len(s)+1);pos=ob==1;n1=np.sum(pos);n0=len(ob)-n1;return float((np.sum(ranks[pos])-n1*(n1+1)/2)/(n1*n0)) if n1 and n0 else 0
PALETTES={"Suitability":["#1a9850","#66bd63","#a6d96a","#fee08b","#fdae61","#d73027"],"Ocean Blue":["#08306b","#08519c","#2171b5","#4292c6","#6baed6","#9ecae1"],"Warm":["#67000d","#a50f15","#cb181d","#ef3b2c","#fb6a4a","#fc9272"],"Viridis":["#440154","#414487","#2a788e","#22a884","#7ad151","#fde725"]}
GROUPS={"Subjective Techniques (Expert Opinion)":["AHP","Fuzzy AHP","MIF","SWARA","PIPRECIA","FUCOM","LBWA","ANP","ROC","Rank Sum","Rank Reciprocal","Rank Exponent","SMART","SWING","SIMOS","Revised SIMOS","Delphi Method","Direct Rating","Point Allocation","Ratio Weighting","Trade-Off Method","Eigenvector Method","LLSM","Thurstone Pairwise","DEMATEL","FARE Method","LMAW Method","OPA Method","RANCOM Method","DIBR Method"],"Objective Techniques (Data Based)":["Entropy","CRITIC","SD Method","MEREC","CILOS","IDOCRIW","Gini Index Method","Coefficient of Variation","Variance Method","Maximizing Deviation","CCSD Method","SECA Method","PSI Method"]}
METHOD={
"AHP":"<b>Analytic Hierarchy Process (Saaty, 1980)</b><br><b>Input:</b> Pairwise comparison of every criterion pair using Saaty 1-9 scale (1=equal, 3=moderate, 5=strong, 7=very strong, 9=extreme importance).<br><b>Steps:</b> 1) Build comparison matrix, 2) Calculate principal eigenvector, 3) Normalize eigenvector to get weights, 4) Check Consistency Ratio (CR).<br><b>Formula:</b> Aw = λmax × w; CI = (λmax - n)/(n - 1); CR = CI/RI.<br><b>Interpretation:</b> CR must be below 0.10, otherwise expert judgement is inconsistent and must be revised.",
"Fuzzy AHP":"<b>Fuzzy Analytic Hierarchy Process (Chang, 1996)</b><br><b>Input:</b> Pairwise comparison like AHP, but judgement is expressed as triangular fuzzy number (l, m, u) to handle uncertainty in expert opinion.<br><b>Steps:</b> 1) Convert Saaty values into fuzzy numbers, 2) Calculate fuzzy synthetic extent for each criterion, 3) Compare degree of possibility, 4) Normalize to get crisp weights.<br><b>Interpretation:</b> Better than AHP when expert opinion is vague or uncertain.",
"MIF":"<b>Multi Influencing Factor (Muthu &amp; Sudhakar, 2018)</b><br><b>Input:</b> For each criterion, count Major Influence (=1.0) and Minor Influence (=0.5) on other criteria.<br><b>Steps:</b> 1) Identify interrelationship among criteria, 2) Add major and minor influence scores, 3) Normalize total score.<br><b>Formula:</b> Weight = (Major + 0.5 × Minor) / Sum of all scores.<br><b>Interpretation:</b> Criterion influencing many others gets higher weight.",
"SWARA":"<b>Step-wise Weight Assessment Ratio Analysis (Keršulienė et al., 2010)</b><br><b>Input:</b> 1) Rank criteria from most to least important, 2) Comparative importance (sj) of each criterion compared to previous one.<br><b>Steps:</b> 1) Rank criteria, 2) Give sj value, 3) Calculate coefficient kj = sj + 1, 4) Recalculate weights qj = q(j-1)/kj, 5) Normalize.<br><b>Interpretation:</b> Simple method, experts directly decide importance difference.",
"PIPRECIA":"<b>Pivot Pairwise Relative Criteria Importance Assessment (Stanujkić et al., 2017)</b><br><b>Input:</b> 1) Rank criteria, 2) Relative importance (sj) compared to previous criterion; sj greater than 1 means more important, less than 1 means less important.<br><b>Steps:</b> 1) Rank criteria, 2) Give sj, 3) Calculate kj = 2 - sj, 4) qj = q(j-1)/kj, 5) Normalize.<br><b>Interpretation:</b> Improvement of SWARA, ranking order can be changed during assessment.",
"FUCOM":"<b>Full Consistency Method (Pamučar et al., 2018)</b><br><b>Input:</b> 1) Rank criteria, 2) Comparative priority (Phi) between consecutive criteria.<br><b>Steps:</b> 1) Rank criteria, 2) Give Phi values, 3) Solve optimization model with full consistency condition, 4) Normalize weights.<br><b>Formula:</b> w(k)/w(k+1) = Phi(k/k+1), and sum of weights = 1.<br><b>Interpretation:</b> Very few comparisons needed, deviation from full consistency (DFC) should be near zero.",
"LBWA":"<b>Level Based Weight Assessment (Žižović &amp; Pamučar, 2019)</b><br><b>Input:</b> 1) Group criteria into levels of importance, 2) Influence value within each level.<br><b>Steps:</b> 1) Select most important criterion, 2) Arrange others in levels, 3) Give influence value, 4) Calculate weight function, 5) Normalize.<br><b>Interpretation:</b> Useful when many criteria are present and grouping is easier than ranking.",
"ANP":"<b>Analytic Network Process (Saaty, 1996)</b><br><b>Input:</b> Pairwise comparison like AHP, but criteria may depend on and influence each other (network, not hierarchy).<br><b>Steps:</b> 1) Build pairwise matrix, 2) Create supermatrix, 3) Raise supermatrix to large power until stable (limit supermatrix), 4) Column values give weights.<br><b>Interpretation:</b> Use when criteria are interdependent, e.g., slope, rainfall and soil influence each other.",
"ROC":"<b>Rank Order Centroid (Barron &amp; Barrett, 1996)</b><br><b>Input:</b> Only rank of each criterion, 1 = most important.<br><b>Formula:</b> w(r) = (1/n) × [1/r + 1/(r+1) + ... + 1/n], where r = rank, n = number of criteria.<br><b>Interpretation:</b> No expert score needed, weight is centroid of all possible weights matching the rank order.",
"Rank Sum":"<b>Rank Sum Method</b><br><b>Input:</b> Only rank of each criterion.<br><b>Formula:</b> w = (n - r + 1) / Sum(n - r + 1), where r = rank.<br><b>Interpretation:</b> Weight decreases linearly with rank. Simple and transparent.",
"Rank Reciprocal":"<b>Rank Reciprocal Method</b><br><b>Input:</b> Only rank of each criterion.<br><b>Formula:</b> w = (1/r) / Sum(1/r).<br><b>Interpretation:</b> Top-ranked criterion gets much higher weight than lower ranks.",
"Rank Exponent":"<b>Rank Exponent Method</b><br><b>Input:</b> Only rank of each criterion.<br><b>Formula:</b> w = (n - r + 1)² / Sum(n - r + 1)².<br><b>Interpretation:</b> Gives stronger importance to top criteria than Rank Sum method.",
"SMART":"<b>Simple Multi-Attribute Rating Technique (Edwards, 1977)</b><br><b>Input:</b> Importance score (0-100) for each criterion, most important criterion gets 100.<br><b>Steps:</b> 1) Rank criteria, 2) Give score to each, 3) Normalize scores.<br><b>Formula:</b> w = Score / Sum of scores.<br><b>Interpretation:</b> Very simple direct rating method.",
"SWING":"<b>SWING Method (von Winterfeldt &amp; Edwards, 1986)</b><br><b>Input:</b> Imagine all criteria at worst level. Which criterion improvement from worst to best is most valuable? Give it 100, others proportionally less.<br><b>Formula:</b> w = Swing score / Sum of swing scores.<br><b>Interpretation:</b> Weight depends on value of change (swing), not only importance.",
"SIMOS":"<b>SIMOS Method (Simos, 1990)</b><br><b>Input:</b> Arrange criteria cards from least to most important; equal importance criteria stay in same group.<br><b>Steps:</b> 1) Order criteria, 2) Position value gives score, 3) Normalize.<br><b>Interpretation:</b> Visual card-sorting method, easy for experts.",
"Revised SIMOS":"<b>Revised SIMOS Method (Figueira &amp; Roy, 2002)</b><br><b>Input:</b> Order criteria like SIMOS, plus blank cards between groups to show importance gap, and ratio (z) between most and least important criterion.<br><b>Steps:</b> 1) Order with blank cards, 2) Give z ratio, 3) Calculate normalized weights.<br><b>Interpretation:</b> More accurate than original SIMOS because gap between criteria is considered.",
"Delphi Method":"<b>Delphi Method (Dalkey &amp; Helmer, 1963)</b><br><b>Input:</b> Importance score from multiple experts in repeated anonymous rounds.<br><b>Steps:</b> 1) Experts give score, 2) Average score is shown to all, 3) Experts revise score, 4) Repeat until consensus, 5) Normalize final average.<br><b>Interpretation:</b> Reduces bias of one expert, best for group decision.",
"Direct Rating":"<b>Direct Rating Method</b><br><b>Input:</b> Direct importance score for each criterion, e.g., 1-10 or 0-100 scale.<br><b>Formula:</b> w = Score / Sum of scores.<br><b>Interpretation:</b> Fastest method, but fully dependent on expert judgement.",
"Point Allocation":"<b>Point Allocation / Constant Sum Method</b><br><b>Input:</b> Distribute total 100 points among all criteria according to importance.<br><b>Formula:</b> w = Allocated points / 100.<br><b>Interpretation:</b> Expert must trade off: giving more points to one criterion means less for others.",
"Ratio Weighting":"<b>Ratio Weighting Method</b><br><b>Input:</b> Least important criterion = 10. Other criteria are rated as ratio of it, e.g., 20 means twice as important.<br><b>Formula:</b> w = Ratio score / Sum of ratio scores.<br><b>Interpretation:</b> Weight shows how many times one criterion is more important than another.",
"Trade-Off Method":"<b>Trade-Off Method</b><br><b>Input:</b> Expert states how much of one criterion can be sacrificed to gain improvement in another criterion.<br><b>Steps:</b> 1) Compare trade-off between criteria pairs, 2) Convert trade-off into score, 3) Normalize.<br><b>Interpretation:</b> Weight reflects real sacrifice value, used in economics and planning.",
"Eigenvector Method":"<b>Eigenvector Method</b><br><b>Input:</b> Pairwise comparison matrix like AHP.<br><b>Formula:</b> Principal eigenvector of matrix, normalized, gives weights: Aw = λmax × w.<br><b>Interpretation:</b> Mathematical core of AHP, without consistency check.",
"LLSM":"<b>Logarithmic Least Squares Method</b><br><b>Input:</b> Pairwise comparison matrix.<br><b>Formula:</b> w(i) = Geometric mean of row i, then normalize.<br><b>Interpretation:</b> Alternative to eigenvector method, minimizes logarithmic error in comparison.",
"Thurstone Pairwise":"<b>Thurstone Pairwise Comparison</b><br><b>Input:</b> Pairwise comparison matrix.<br><b>Steps:</b> 1) Divide each column by column sum, 2) Average of each row gives weight.<br><b>Interpretation:</b> Simple approximation of AHP weight, easy to calculate manually.",
"DEMATEL":"<b>Decision Making Trial and Evaluation Laboratory (Gabus &amp; Fontela, 1972)</b><br><b>Input:</b> Direct influence of each criterion on every other criterion, scale 0 = no influence to 4 = very high influence. Diagonal = 0.<br><b>Steps:</b> 1) Normalize direct relation matrix, 2) Calculate total relation matrix T = N(I - N)⁻¹, 3) Row sum (D) + Column sum (R) = prominence, 4) Normalize D + R.<br><b>Interpretation:</b> D - R positive = cause criterion, negative = effect criterion.",
"FARE Method":"<b>Factor Relationship Method (Ginevičius, 2008)</b><br><b>Input:</b> Importance score of each criterion based on its relationship with other criteria.<br><b>Steps:</b> 1) Select most important criterion, 2) Rate others in relation to it, 3) Normalize scores.<br><b>Interpretation:</b> Considers interrelationship among criteria like DEMATEL but simpler.",
"LMAW Method":"<b>Logarithm Methodology of Additive Weights (Pamučar et al., 2021)</b><br><b>Input:</b> Expert priority score for each criterion.<br><b>Formula:</b> w = ln(score + 1) / Sum of ln(score + 1).<br><b>Interpretation:</b> Logarithm reduces extreme difference between high and low scores.",
"OPA Method":"<b>Ordinal Priority Approach (Ataei et al., 2020)</b><br><b>Input:</b> Only rank of criteria, no pairwise comparison needed.<br><b>Formula:</b> w(r) = [1/r] / Sum(1/r), adjusted by rank position in optimization model.<br><b>Interpretation:</b> Works with incomplete information, only ordinal rank is enough.",
"RANCOM Method":"<b>Ranking Comparison Method (Więckowski et al., 2023)</b><br><b>Input:</b> Only rank of each criterion.<br><b>Steps:</b> 1) Compare every criterion pair by rank, 2) Better rank = 1 point, equal = 0.5, worse = 0, 3) Sum points, 4) Normalize.<br><b>Interpretation:</b> New method, converts rank order into weight by pairwise rank comparison.",
"DIBR Method":"<b>Defining Interrelationships Between Ranked Criteria (Pamučar et al., 2023)</b><br><b>Input:</b> 1) Rank criteria, 2) Comparative importance between consecutive ranked criteria, like SWARA.<br><b>Steps:</b> 1) Rank criteria, 2) Give importance difference, 3) Calculate q values step by step, 4) Normalize.<br><b>Interpretation:</b> Focuses on interrelationship between neighbouring ranked criteria.",
"Entropy":"<b>Shannon Entropy Method (Shannon, 1948)</b><br><b>Input:</b> Data value of each criterion for all alternatives/pixels. No expert opinion.<br><b>Steps:</b> 1) Normalize data into proportion p, 2) Calculate entropy e = -k × Sum(p × ln p), 3) Divergence d = 1 - e, 4) Normalize d.<br><b>Interpretation:</b> Criterion with more variation in data gets higher weight, uniform data gets low weight.",
"CRITIC":"<b>Criteria Importance Through Intercriteria Correlation (Diakoulaki et al., 1995)</b><br><b>Input:</b> Data matrix of criteria and alternatives.<br><b>Steps:</b> 1) Normalize data, 2) Calculate standard deviation (contrast), 3) Calculate correlation with other criteria (conflict), 4) Information C = SD × Sum(1 - correlation), 5) Normalize C.<br><b>Interpretation:</b> Criterion with high variation and low correlation with others gets higher weight.",
"SD Method":"<b>Standard Deviation Method</b><br><b>Input:</b> Data values of each criterion.<br><b>Formula:</b> w = SD of criterion / Sum of SD of all criteria.<br><b>Interpretation:</b> More spread in data means more discriminating power, so higher weight.",
"MEREC":"<b>Method based on Removal Effects of Criteria (Keshavarz-Ghorabaee et al., 2021)</b><br><b>Input:</b> Data matrix of criteria and alternatives.<br><b>Steps:</b> 1) Normalize data, 2) Calculate overall performance, 3) Remove one criterion at a time, 4) Measure change in performance, 5) Normalize removal effect.<br><b>Interpretation:</b> Criterion whose removal changes result most is most important.",
"CILOS":"<b>Criterion Impact Loss Method (Zavadskas &amp; Podvezko, 2016)</b><br><b>Input:</b> Data matrix of criteria and alternatives.<br><b>Steps:</b> 1) Normalize data by maximum value, 2) Calculate impact loss when criterion is not at best value, 3) Normalize loss.<br><b>Interpretation:</b> Higher loss of impact means criterion is more important.",
"IDOCRIW":"<b>Integrated Determination of Objective Criteria Weights (Zavadskas &amp; Podvezko, 2016)</b><br><b>Input:</b> Data matrix.<br><b>Formula:</b> w = Entropy weight × CILOS weight, then normalize.<br><b>Interpretation:</b> Combines two objective methods for more balanced weight.",
"Gini Index Method":"<b>Gini Index Method</b><br><b>Input:</b> Data values of each criterion.<br><b>Formula:</b> Gini = Sum|xi - xj| / (2n × Sum xi), then normalize.<br><b>Interpretation:</b> Higher inequality/variation in data gives higher weight.",
"Coefficient of Variation":"<b>Coefficient of Variation Method</b><br><b>Input:</b> Data values of each criterion.<br><b>Formula:</b> CV = SD / Mean; w = CV / Sum of CV.<br><b>Interpretation:</b> Relative variation is considered, so criteria with different units can be compared.",
"Variance Method":"<b>Variance Method</b><br><b>Input:</b> Data values of each criterion.<br><b>Formula:</b> w = Variance / Sum of variance.<br><b>Interpretation:</b> Similar to SD method, but variance gives extra importance to highly variable criteria.",
"Maximizing Deviation":"<b>Maximizing Deviation Method (Wang, 1997)</b><br><b>Input:</b> Normalized data matrix.<br><b>Steps:</b> 1) Normalize data, 2) Calculate total deviation of each criterion from its mean, 3) Normalize deviation.<br><b>Interpretation:</b> Criterion that separates alternatives most gets highest weight.",
"CCSD Method":"<b>Correlation Coefficient and Standard Deviation Method</b><br><b>Input:</b> Data matrix.<br><b>Formula:</b> w = SD × √(1 - mean correlation), then normalize.<br><b>Interpretation:</b> Combines variation and independence: high SD and low correlation gives high weight.",
"SECA Method":"<b>Simultaneous Evaluation of Criteria and Alternatives (Keshavarz-Ghorabaee et al., 2018)</b><br><b>Input:</b> Data matrix.<br><b>Steps:</b> 1) Normalize data, 2) Calculate SD and correlation-based conflict like CRITIC, 3) Solve optimization to get weights.<br><b>Interpretation:</b> Weight and alternative ranking are calculated together.",
"PSI Method":"<b>Preference Selection Index Method (Maniya &amp; Bhatt, 2010)</b><br><b>Input:</b> Data matrix, no expert opinion and no relative importance needed.<br><b>Steps:</b> 1) Normalize data by maximum, 2) Calculate mean, 3) Preference variation = Sum(normalized - mean)², 4) Deviation = |1 - preference variation|, 5) Normalize.<br><b>Interpretation:</b> Criterion with suitable variation for selection gets higher weight.",
}
LABELS=["Very Low Suitability","Low Suitability","Moderate Suitability","High Suitability","Very High Suitability"];COLOURS=["#d73027","#fdae61","#fee08b","#a6d96a","#1a9850"]
def norm(w):
    w=np.abs(np.array(w,float))+1e-12;return w/w.sum()
def objective(t,d):
    d=np.asarray(d,float);d=np.where(d<=0,np.nanmin(d[d>0]) if np.any(d>0) else 1,d);n,m=d.shape
    if t=="Entropy":
        p=d/d.sum(1,keepdims=True);return norm(1+np.sum(p*np.log(p+1e-12),1)/np.log(m))
    if t in["CRITIC","SECA Method"]:
        nd=(d-d.min(1,keepdims=True))/(d.max(1,keepdims=True)-d.min(1,keepdims=True)+1e-12);c=np.nan_to_num(np.corrcoef(nd),nan=0) if n>1 else np.ones((1,1));return norm(nd.std(1)*np.sum(1-c,1))
    if t=="SD Method":return norm(d.std(1))
    if t=="MEREC":
        nd=np.min(d,1,keepdims=True)/d;s=np.log(1+np.sum(np.abs(np.log(nd+1e-12)),1)/m);e=[]
        for j in range(n):
            o=[k for k in range(n) if k!=j];e.append(abs(s[j]-np.mean(np.log(1+np.sum(np.abs(np.log(nd[o]+1e-12)),1)/m)))+1e-9)
        return norm(e)
    if t=="CILOS":
        nd=d/d.max(1,keepdims=True);return norm(np.abs(1-nd.mean(1))+d.std(1)/d.mean(1))
    if t=="IDOCRIW":return norm(objective("Entropy",d)*objective("CILOS",d))
    if t=="Gini Index Method":return norm([np.sum(np.abs(r[:,None]-r[None,:]))/(2*len(r)*np.sum(r)) for r in d])
    if t=="Coefficient of Variation":return norm(d.std(1)/d.mean(1))
    if t=="Variance Method":return norm(d.var(1))
    if t=="Maximizing Deviation":
        nd=d/d.max(1,keepdims=True);return norm(np.sum(np.abs(nd-nd.mean(1,keepdims=True)),1))
    if t=="CCSD Method":
        c=np.nan_to_num(np.corrcoef(d),nan=0) if n>1 else np.ones((1,1));mc=(np.sum(c,1)-1)/max(n-1,1);return norm(d.std(1)*np.sqrt(np.maximum(1-mc,.01)))
    if t=="PSI Method":
        nd=d/d.max(1,keepdims=True);return norm(np.abs(1-np.sum((nd-nd.mean(1,keepdims=True))**2,1)/m))
    raise ValueError("Unknown objective technique")
def fuzzy_mem(a,ft,direction,lo,hi):
    x=np.clip((a-lo)/(hi-lo+1e-12),0,1);m=x if ft=="Linear" else 1/(1+np.exp(-10*(x-.5))) if ft=="Sigmoidal" else x**2 if ft=="J-Shaped" else np.exp(-.5*((x-.5)/.2)**2);return np.clip(1-m if direction.startswith("Cost") else m,0,1)
def dms(v,lat):
    dr=("N" if v>=0 else "S") if lat else ("E" if v>=0 else "W");v=abs(v);d=int(v);mf=(v-d)*60;mi=int(mf);s=(mf-mi)*60;return f"{d}°{mi:02d}'{s:05.2f}\"{dr}"
def latlon(x,y,proj):
    try:
        s=osr.SpatialReference(wkt=proj);t=osr.SpatialReference();t.ImportFromEPSG(4326);s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER);t.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER);lo,la,_=osr.CoordinateTransformation(s,t).TransformPoint(x,y);return la,lo
    except Exception:
        return y,x
class TableWindow(QDialog):
    def __init__(self,title,headers,rows,parent=None):
        super().__init__(parent);self.setWindowTitle(title);self.resize(800,450);self.headers=headers;self.rows=rows;lay=QVBoxLayout(self);lay.addWidget(title_label(title));t=QTableWidget(len(rows),len(headers));t.setHorizontalHeaderLabels(headers)
        for i,r in enumerate(rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        lay.addWidget(t);b=QPushButton("Export Table as CSV");b.clicked.connect(self.export);lay.addWidget(b);style(self)
    def export(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(self.headers);w.writerows(self.rows)
class ChartWindow(QDialog):
    def __init__(self,title,names,weights,parent=None):
        super().__init__(parent);self.names=names;self.weights=np.array(weights,float);self.setWindowTitle(title+" - Chart");self.resize(850,620);lay=QVBoxLayout(self);lay.addWidget(title_label(title+"  |  Criteria Weight Chart"));e=QHBoxLayout();self.kind=QComboBox();self.kind.addItems(["Horizontal Bar","Vertical Bar","Pie","Donut","Line","Radar"]);self.pal=QComboBox();self.pal.addItems(PALETTES.keys());self.tt=QLineEdit(title+" Criteria Weight");self.fs=QSpinBox();self.fs.setRange(8,24);self.fs.setValue(11)
        for w in[QLabel("Chart:"),self.kind,QLabel("Colour:"),self.pal,QLabel("Title:"),self.tt,QLabel("Font:"),self.fs]:e.addWidget(w)
        lay.addLayout(e);self.fig=Figure(figsize=(8,5));self.canvas=FigureCanvas(self.fig);lay.addWidget(self.canvas);r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);style(self);self.draw()
    def exp(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def draw(self):
        o=np.argsort(-self.weights);names=[self.names[i] for i in o];v=self.weights[o]*100;c=(PALETTES[self.pal.currentText()]*4)[:len(names)];k=self.kind.currentText();f=self.fs.value();self.fig.clear()
        if k=="Radar":
            ax=self.fig.add_subplot(111,polar=True);a=np.linspace(0,2*np.pi,len(names),endpoint=False);ax.plot(np.r_[a,a[0]],np.r_[v,v[0]],color=c[0],lw=2);ax.fill(np.r_[a,a[0]],np.r_[v,v[0]],color=c[0],alpha=.3);ax.set_xticks(a);ax.set_xticklabels(names,fontsize=f)
        else:
            ax=self.fig.add_subplot(111)
            if k=="Horizontal Bar":ax.barh(names[::-1],v[::-1],color=c[::-1],edgecolor="black")
            elif k=="Vertical Bar":ax.bar(names,v,color=c,edgecolor="black");ax.tick_params(axis="x",rotation=30)
            elif k in["Pie","Donut"]:ax.pie(v,labels=names,autopct="%1.1f%%",colors=c,textprops={"fontsize":f},wedgeprops=dict(width=.45 if k=="Donut" else 1,edgecolor="white"))
            else:ax.plot(names,v,marker="o",color=c[0],lw=2);ax.tick_params(axis="x",rotation=30)
            ax.grid(alpha=.3);ax.tick_params(labelsize=f)
        ax.set_title(self.tt.text(),fontsize=f+2);self.fig.tight_layout();self.canvas.draw()
class SensitivityWindow(QDialog):
    def __init__(self,tech,names,weights,parent=None):
        super().__init__(parent);self.tech=tech;self.names=names;self.w=np.array(weights,float);self.ch=np.array([-25,-20,-15,-10,-5,0,5,10,15,20,25],float);self.setWindowTitle(tech+" - Sensitivity");self.resize(900,650);lay=QVBoxLayout(self);lay.addWidget(title_label(tech+"  |  Sensitivity Analysis"));e=QHBoxLayout();self.kind=QComboBox();self.kind.addItems(["Multi-Line","Tornado","Heatmap","Rank Stability"]);self.focus=QComboBox();self.focus.addItems(names);self.tt=QLineEdit(tech+" Sensitivity")
        for w in[QLabel("Chart:"),self.kind,QLabel("Varied:"),self.focus,QLabel("Title:"),self.tt]:e.addWidget(w)
        lay.addLayout(e);self.fig=Figure(figsize=(8.5,5));self.canvas=FigureCanvas(self.fig);lay.addWidget(self.canvas);r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);style(self);self.draw()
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
            for j,n in enumerate(self.names):ax.plot(self.ch,data[:,j],marker="o",label=n)
            ax.legend(ncol=2)
        elif k=="Tornado":
            lo=[self.varied(i)[0,i]*100 for i in range(len(self.names))];hi=[self.varied(i)[-1,i]*100 for i in range(len(self.names))];ax.barh(self.names,np.array(hi)-np.array(lo),left=lo,color="#35b58a",edgecolor="black")
        elif k=="Heatmap":
            im=ax.imshow((data-self.w*100).T,cmap="RdYlGn",aspect="auto");ax.set_yticks(range(len(self.names)));ax.set_yticklabels(self.names);self.fig.colorbar(im,ax=ax)
        else:
            ranks=np.array([len(self.names)-np.argsort(np.argsort(r)) for r in data])
            for j,n in enumerate(self.names):ax.plot(self.ch,ranks[:,j],marker="o",label=n)
            ax.invert_yaxis();ax.legend(ncol=2)
        ax.grid(alpha=.3);ax.set_title(self.tt.text()+"\n"+k);self.fig.tight_layout();self.canvas.draw()
class ReclassifyWindow(QDialog):
    def __init__(self,name,rules,values,fuzzy=None,parent=None):
        super().__init__(parent);self.setWindowTitle("Reclassify - "+name);self.resize(700,540);self.values=np.array(values,float);lay=QVBoxLayout(self);lay.addWidget(title_label("Reclassification  |  "+name));r=QHBoxLayout();self.method=QComboBox();self.method.addItems(["Manual","Equal Interval","Quantile","Jenks Natural Breaks","Standard Deviation","Fuzzy Membership"]);self.direction=QComboBox();self.direction.addItems(["Benefit (Higher is Better)","Cost (Lower is Better)"]);self.ftype=QComboBox();self.ftype.addItems(["Linear","Sigmoidal","J-Shaped","Gaussian"])
        if fuzzy:self.method.setCurrentText("Fuzzy Membership");self.direction.setCurrentText(fuzzy["direction"]);self.ftype.setCurrentText(fuzzy["type"])
        b=QPushButton("Apply Method");b.clicked.connect(self.apply)
        for w in[QLabel("Method:"),self.method,QLabel("Direction:"),self.direction,QLabel("Fuzzy:"),self.ftype,b]:r.addWidget(w)
        lay.addLayout(r);self.table=QTableWidget(len(rules),3);self.table.setHorizontalHeaderLabels(["From","To","Score"])
        for i,(a,b2,s) in enumerate(rules):
            for j,v in enumerate([a,b2,s]):self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if j<2 else str(v)))
        lay.addWidget(self.table);b2=QPushButton("Save Reclassification");b2.clicked.connect(self.accept);lay.addWidget(b2);style(self)
    def apply(self):
        m=self.method.currentText()
        if m in["Manual","Fuzzy Membership"]:return
        lo,hi=float(self.values.min()),float(self.values.max())
        if m=="Equal Interval":br=np.linspace(lo,hi,6)
        elif m=="Quantile":br=np.quantile(self.values,[0,.2,.4,.6,.8,1])
        elif m=="Jenks Natural Breaks":
            cen=np.quantile(self.values,[.1,.3,.5,.7,.9])
            for _ in range(50):
                g=np.argmin(np.abs(self.values[:,None]-cen[None,:]),1);cen=np.sort([self.values[g==i].mean() if np.any(g==i) else cen[i] for i in range(5)])
            br=np.array([lo]+[(cen[i]+cen[i+1])/2 for i in range(4)]+[hi])
        else:
            mean,sd=self.values.mean(),self.values.std();br=np.array(sorted([min(max(x,lo),hi) for x in[lo,mean-1.5*sd,mean-.5*sd,mean+.5*sd,mean+1.5*sd,hi]]))
        scores=[5,4,3,2,1] if self.direction.currentText().startswith("Cost") else[1,2,3,4,5];self.table.setRowCount(5)
        for i in range(5):
            self.table.setItem(i,0,QTableWidgetItem(f"{br[i]:.4f}"));self.table.setItem(i,1,QTableWidgetItem(f"{br[i+1]:.4f}"));self.table.setItem(i,2,QTableWidgetItem(str(scores[i])))
    def get_fuzzy(self):return {"type":self.ftype.currentText(),"direction":self.direction.currentText(),"low":float(self.values.min()),"high":float(self.values.max())} if self.method.currentText()=="Fuzzy Membership" else None
    def get_rules(self):return [(float(self.table.item(i,0).text()),float(self.table.item(i,1).text()),float(self.table.item(i,2).text())) for i in range(self.table.rowCount())]
class ResultWindow(QDialog):
    def __init__(self,rows,parent=None):
        super().__init__(parent);self.rows=rows;self.setWindowTitle("Final Map - Data and Chart");self.resize(900,720);lay=QVBoxLayout(self);lay.addWidget(title_label("Final Map  |  Area Statistics"));t=QTableWidget(len(rows),5);t.setHorizontalHeaderLabels(["Class","Suitability","Pixel Count","Area (km2)","Area (%)"])
        for i,r in enumerate(rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        lay.addWidget(t);e=QHBoxLayout();self.kind=QComboBox();self.kind.addItems(["Vertical Bar","Horizontal Bar","Pie","Donut"]);self.tt=QLineEdit("Suitability Class Distribution (%)")
        for w in[QLabel("Chart:"),self.kind,QLabel("Title:"),self.tt]:e.addWidget(w)
        lay.addLayout(e);self.fig=Figure(figsize=(8,4.5));self.canvas=FigureCanvas(self.fig);lay.addWidget(self.canvas);b=QPushButton("Update Chart");b.clicked.connect(self.draw);lay.addWidget(b);style(self);self.draw()
    def draw(self):
        v=np.array([float(r[4]) for r in self.rows]);k=self.kind.currentText();self.fig.clear();ax=self.fig.add_subplot(111)
        if k=="Vertical Bar":ax.bar(LABELS,v,color=COLOURS,edgecolor="black");ax.tick_params(axis="x",rotation=20)
        elif k=="Horizontal Bar":ax.barh(LABELS[::-1],v[::-1],color=COLOURS[::-1],edgecolor="black")
        else:ax.pie(v,labels=LABELS,autopct="%1.1f%%",colors=COLOURS,wedgeprops=dict(width=.45 if k=="Donut" else 1,edgecolor="white"))
        ax.set_title(self.tt.text());ax.grid(alpha=.3);self.fig.tight_layout();self.canvas.draw()
class ValidationChartWindow(QDialog):
    def __init__(self,metrics,roc,prc,conf,data,parent=None):
        super().__init__(parent);self.metrics=metrics;self.roc=roc;self.prc=prc;self.conf=conf;self.data=data;self.setWindowTitle("Validation Diagram");self.resize(900,680);lay=QVBoxLayout(self);lay.addWidget(title_label("Model Validation  |  Diagram"));e=QHBoxLayout();self.kind=QComboBox();self.kind.addItems(["ROC Curve","Precision-Recall Curve","Confusion Matrix","Metrics Bar Chart","Score Distribution","Taylor Diagram","Calibration Curve","Lift Chart","Cumulative Gain Chart","KS Plot","Density Plot","Box Plot","Threshold vs Metrics","Radar Chart","Predicted vs Observed"]);self.pal=QComboBox();self.pal.addItems(PALETTES.keys());self.tt=QLineEdit("Model Validation");self.fs=QSpinBox();self.fs.setRange(8,24);self.fs.setValue(11)
        for w in[QLabel("Diagram:"),self.kind,QLabel("Colour:"),self.pal,QLabel("Title:"),self.tt,QLabel("Font:"),self.fs]:e.addWidget(w)
        lay.addLayout(e);self.fig=Figure(figsize=(8,5));self.canvas=FigureCanvas(self.fig);lay.addWidget(self.canvas);r=QHBoxLayout()
        for txt,fn in[("Update Chart",self.draw),("Export PNG",lambda:self.exp("png")),("Export PDF",lambda:self.exp("pdf"))]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);style(self);self.draw()
    def exp(self,x):
        p,_=QFileDialog.getSaveFileName(self,"Save","",f"{x.upper()} File (*.{x})")
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def draw(self):
        k=self.kind.currentText();c=PALETTES[self.pal.currentText()]*4;s,ob,prob=self.data;m=self.metrics;f=self.fs.value();self.fig.clear()
        if k=="Taylor Diagram":
            ax=self.fig.add_subplot(111,polar=True);so=np.std(ob);sp=np.std(prob);corr=max(min(m["Correlation"],1),-1);ax.scatter([0],[so],s=140,color=c[5],label="Observed",edgecolor="black");ax.scatter([np.arccos(corr)],[sp],s=140,color=c[0],label="Model",edgecolor="black");ax.set_thetamin(0);ax.set_thetamax(90);ax.set_ylim(0,max(so,sp)*1.3);ax.legend(fontsize=f)
        elif k=="Radar Chart":
            names=["ROC-AUC","PR-AUC","Accuracy","Sensitivity","Specificity","Precision","F1-Score"];v=[m[x] for x in names];ax=self.fig.add_subplot(111,polar=True);a=np.linspace(0,2*np.pi,len(names),endpoint=False);ax.plot(np.r_[a,a[0]],v+[v[0]],color=c[0],lw=2,marker="o");ax.fill(np.r_[a,a[0]],v+[v[0]],color=c[0],alpha=.3);ax.set_xticks(a);ax.set_xticklabels(names,fontsize=f);ax.set_ylim(0,1)
        else:
            ax=self.fig.add_subplot(111)
            if k=="ROC Curve":ax.plot(self.roc[0],self.roc[1],color=c[0],lw=2.5,label=f"AUC={m['ROC-AUC']:.3f} (95% CI: {m['ROC-AUC CI Low']:.3f}-{m['ROC-AUC CI High']:.3f})");ax.plot([0,1],[0,1],"k--");ax.set_xlabel("False Positive Rate");ax.set_ylabel("True Positive Rate")
            elif k=="Precision-Recall Curve":ax.plot(self.prc[0],self.prc[1],color=c[0],lw=2.5,label=f"AUC={m['PR-AUC']:.3f}");ax.set_xlabel("Recall");ax.set_ylabel("Precision")
            elif k=="Confusion Matrix":
                tp,fp,fn,tn=self.conf;mat=np.array([[tn,fp],[fn,tp]]);ax.imshow(mat,cmap="Greens")
                for i,row in enumerate([["TN","FP"],["FN","TP"]]):
                    for j in range(2):ax.text(j,i,f"{row[j]}\n{mat[i,j]}",ha="center",va="center",fontweight="bold",fontsize=f)
            elif k=="Metrics Bar Chart":
                names=list(m.keys());ax.barh(names[::-1],list(m.values())[::-1],color=c[:len(names)][::-1],edgecolor="black")
            elif k=="Score Distribution":ax.hist(s[ob==1],bins=10,alpha=.75,color=c[0],label="Observed 1");ax.hist(s[ob==0],bins=10,alpha=.75,color=c[5],label="Observed 0")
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
                    data=s[ob==val];bw=max(np.std(data),.2);den=np.mean(np.exp(-.5*((x[:,None]-data[None,:])/bw)**2),1);ax.plot(x,den,color=col,lw=2.5,label=lab);ax.fill_between(x,den,alpha=.25,color=col)
            elif k=="Box Plot":ax.boxplot([s[ob==0],s[ob==1]],labels=["Observed 0","Observed 1"],patch_artist=True)
            elif k=="Threshold vs Metrics":
                ths=np.linspace(1.5,4.5,31);ax.plot(ths,[np.mean((s>th).astype(int)==ob) for th in ths],marker="o",color=c[0],label="Accuracy")
            else:ax.scatter(prob,ob,color=c[0],edgecolor="black");ax.plot([0,1],[0,1],"k--")
            ax.grid(alpha=.3);ax.tick_params(labelsize=f)
            if ax.get_legend_handles_labels()[0]:ax.legend(fontsize=f)
        ax.set_title(self.tt.text()+"\n"+k,fontsize=f+2,fontweight="bold");self.fig.tight_layout();self.canvas.draw()
class ValidationWindow(QDialog):
    def __init__(self,result=None,gt=None,proj=None,parent=None):
        super().__init__(parent);self.result=result;self.gt=gt;self.proj=proj;self.metrics=None;self.windows=[];self.chosen=[];self.setWindowTitle("GeoMCDM Pro - Model Validation");self.resize(1050,720);outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();lay=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc);lay.addWidget(title_label("GeoMCDM Pro  |  Model Validation"));lay.addWidget(subtitle_label("<b>19+ validation techniques:</b> ROC-AUC with 95% CI, PR-AUC, K-Fold AUC, Accuracy, Sensitivity, Specificity, Precision, F1, Kappa, MCC, TSS and more."));r=QHBoxLayout();b=QPushButton("1. Upload Suitability Map");b.clicked.connect(self.upload);self.maplab=QLabel("Map: loaded" if result is not None else "Map: not loaded");r.addWidget(b);r.addWidget(self.maplab);lay.addLayout(r);r=QHBoxLayout();self.method=QComboBox();self.method.addItems(["Random","Stratified Random","Purposive","Balanced","Spatial Block"]);self.npnt=QSpinBox();self.npnt.setRange(10,5000);self.npnt.setValue(100);self.th=QDoubleSpinBox();self.th.setRange(1,5);self.th.setValue(3);self.kfold=QComboBox();self.kfold.addItems(["5-Fold","10-Fold"]);b=QPushButton("2. Generate Points");b.clicked.connect(self.generate)
        for w in[QLabel("Sampling:"),self.method,QLabel("Points:"),self.npnt,QLabel("Threshold:"),self.th,QLabel("Cross Validation:"),self.kfold,b]:r.addWidget(w)
        lay.addLayout(r);self.table=QTableWidget();self.table.setMinimumHeight(260);lay.addWidget(self.table);r=QHBoxLayout()
        for txt,fn in[("Export Points (CSV)",self.exp_points),("Export Points (GeoPackage/Shapefile)",self.exp_vector),("Import Observed CSV",self.imp_obs),("Calculate Validation",self.calc),("Export Statistics (CSV)",self.exp_stats)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);self.status=subtitle_label("Status: Upload map, generate points. Map and points will show in QGIS.");lay.addWidget(self.status);style(self)
        if result is not None and gt is not None:self.show_result_map()
    def show_map(self,path):
        for lyr in list(QgsProject.instance().mapLayers().values()):
            if lyr.name()=="Validation Map":QgsProject.instance().removeMapLayer(lyr.id())
        layer=QgsRasterLayer(path,"Validation Map")
        if layer.isValid():QgsProject.instance().addMapLayer(layer)
    def show_result_map(self):
        p=os.path.join(tempfile.gettempdir(),f"geomcdm_val_{int(time.time()*1000)}.tif");out=gdal.GetDriverByName("GTiff").Create(p,self.result.shape[1],self.result.shape[0],1,gdal.GDT_Float32);out.SetGeoTransform(self.gt);out.SetProjection(self.proj);band=out.GetRasterBand(1);a=self.result.copy();a[a<=0]=-9999;band.WriteArray(a);band.SetNoDataValue(-9999);out=None;self.show_map(p)
    def show_points(self,chosen):
        for lyr in list(QgsProject.instance().mapLayers().values()):
            if lyr.name()=="Validation Points":QgsProject.instance().removeMapLayer(lyr.id())
        crs=osr.SpatialReference(wkt=self.proj);auth=crs.GetAuthorityName(None);code=crs.GetAuthorityCode(None);uri=f"Point?crs={auth}:{code}" if auth and code else "Point";layer=QgsVectorLayer(uri,"Validation Points","memory");feats=[]
        for rr,cc in chosen:
            x=self.gt[0]+(cc+.5)*self.gt[1];y=self.gt[3]+(rr+.5)*self.gt[5];feat=QgsFeature();feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x,y)));feats.append(feat)
        layer.dataProvider().addFeatures(feats);layer.updateExtents();QgsProject.instance().addMapLayer(layer)
    def upload(self):
        p,_=QFileDialog.getOpenFileName(self,"Select Map","","Raster Files (*.tif *.tiff *.img);;All Files (*)")
        if not p:return
        ds=gdal.Open(p);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
        if nd is not None:a[a==nd]=0
        self.result=a;self.gt=ds.GetGeoTransform();self.proj=ds.GetProjection();self.maplab.setText("Map: "+os.path.basename(p));self.show_map(p);self.status.setText("Status: Map is now visible in QGIS. Generate points.")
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
                        r1,r2,c1,c2=br*rows//5,(br+1)*rows//5,bc*cols//5,(bc+1)*cols//5;cells=np.argwhere(self.result[r1:r2,c1:c2]>0)
                        if len(cells):
                            for rr,cc in cells[rng.choice(len(cells),min(max(1,n//25),len(cells)),replace=False)]:chosen.append([r1+rr,c1+cc])
                rng.shuffle(chosen);chosen=chosen[:n]
            else:
                order=np.argsort(self.result[self.result>0]);vl=valid.tolist();h=n//2;chosen=[vl[i] for i in order[:h]]+[vl[i] for i in order[-h:]];rng.shuffle(chosen)
            self.chosen=chosen;self.table.setRowCount(len(chosen));self.table.setColumnCount(9);self.table.setHorizontalHeaderLabels(["Sl No","Latitude (DMS)","Longitude (DMS)","Latitude","Longitude","Score","Rank","Label","Observed"])
            for i,(rr,cc) in enumerate(chosen):
                x=self.gt[0]+(cc+.5)*self.gt[1];y=self.gt[3]+(rr+.5)*self.gt[5];la,lo=latlon(x,y,self.proj);s=float(self.result[rr,cc]);vals=[i+1,dms(la,True),dms(lo,False),f"{la:.6f}",f"{lo:.6f}",f"{s:.3f}",min(max(int(np.ceil(s)),1),5),1 if s>self.th.value() else 0,""]
                for j,v in enumerate(vals):self.table.setItem(i,j,QTableWidgetItem(str(v)))
            self.show_points(chosen);self.status.setText(f"Status: {len(chosen)} points generated and visible in QGIS as 'Validation Points'.")
        except Exception as e:QMessageBox.warning(self,"Sampling Error",str(e))
    def exp_points(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8-sig") as f:
                w=csv.writer(f);w.writerow(["sl_no","latitude_dms","longitude_dms","latitude","longitude","score","rank","label","observed"])
                for i in range(self.table.rowCount()):w.writerow([self.table.item(i,j).text() if self.table.item(i,j) else "" for j in range(9)])
    def exp_vector(self):
        try:
            if not self.chosen:raise ValueError("Generate points first.")
            p,_=QFileDialog.getSaveFileName(self,"Save Points","","GeoPackage (*.gpkg);;Shapefile (*.shp)")
            if not p:return
            driver=ogr.GetDriverByName("GPKG" if p.lower().endswith(".gpkg") else "ESRI Shapefile")
            if os.path.exists(p):driver.DeleteDataSource(p)
            ds=driver.CreateDataSource(p);srs=osr.SpatialReference(wkt=self.proj);layer=ds.CreateLayer("validation_points",srs,ogr.wkbPoint)
            for name,typ in[("sl_no",ogr.OFTInteger),("latitude",ogr.OFTReal),("longitude",ogr.OFTReal),("score",ogr.OFTReal),("rank",ogr.OFTInteger),("label",ogr.OFTInteger),("observed",ogr.OFTInteger)]:layer.CreateField(ogr.FieldDefn(name,typ))
            for i,(rr,cc) in enumerate(self.chosen):
                x=self.gt[0]+(cc+.5)*self.gt[1];y=self.gt[3]+(rr+.5)*self.gt[5];feat=ogr.Feature(layer.GetLayerDefn());feat.SetField("sl_no",i+1)
                for j,name in[(3,"latitude"),(4,"longitude"),(5,"score")]:feat.SetField(name,float(self.table.item(i,j).text()))
                for j,name in[(6,"rank"),(7,"label")]:feat.SetField(name,int(float(self.table.item(i,j).text())))
                ob=self.table.item(i,8).text().strip() if self.table.item(i,8) else ""
                if ob:feat.SetField("observed",int(float(ob)))
                pt=ogr.Geometry(ogr.wkbPoint);pt.AddPoint(x,y);feat.SetGeometry(pt);layer.CreateFeature(feat)
            ds=None;QMessageBox.information(self,"GeoMCDM Pro","Points exported successfully:\n"+p)
        except Exception as e:QMessageBox.warning(self,"Export Error",str(e))
    def imp_obs(self):
        p,_=QFileDialog.getOpenFileName(self,"Select CSV","","CSV File (*.csv)")
        if p:
            with open(p,newline="",encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    sl=int(float(row.get("sl_no") or 0));ob=row.get("observed")
                    if ob and 1<=sl<=self.table.rowCount():self.table.setItem(sl-1,8,QTableWidgetItem(str(int(float(ob)))))
    def calc(self):
        try:
            s=[];lab=[];ob=[]
            for i in range(self.table.rowCount()):
                txt=self.table.item(i,8).text().strip() if self.table.item(i,8) else ""
                if txt:s.append(float(self.table.item(i,5).text()));lab.append(int(self.table.item(i,7).text()));ob.append(int(float(txt)))
            s=np.array(s);lab=np.array(lab);ob=np.array(ob)
            if len(ob)<10 or len(np.unique(ob))<2 or len(np.unique(lab))<2:raise ValueError("Fill Observed 1 and 0 for at least 10 points. Use Balanced sampling.")
            tp=int(np.sum((lab==1)&(ob==1)));tn=int(np.sum((lab==0)&(ob==0)));fp=int(np.sum((lab==1)&(ob==0)));fn=int(np.sum((lab==0)&(ob==1)));acc=(tp+tn)/len(ob);se=tp/(tp+fn) if tp+fn else 0;sp=tn/(tn+fp) if tn+fp else 0;pr=tp/(tp+fp) if tp+fp else 0;npv=tn/(tn+fn) if tn+fn else 0;f1=2*pr*se/(pr+se) if pr+se else 0;pe=((tp+fp)*(tp+fn)+(fn+tn)*(fp+tn))/len(ob)**2;prob=np.clip((s-1)/4,.001,.999);fpr=[0];tpr=[0];prec=[1];rec=[0]
            for th in np.sort(np.unique(s))[::-1]:
                pred=s>=th;a=np.sum(pred&(ob==1));b=np.sum(pred&(ob==0));tpr.append(a/np.sum(ob==1));fpr.append(b/np.sum(ob==0));prec.append(a/(a+b) if a+b else 1);rec.append(a/np.sum(ob==1))
            fpr.append(1);tpr.append(1);den=math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn)) or 1;rng=np.random.default_rng(42);boot=[]
            for _ in range(1000):
                idx=rng.choice(len(ob),len(ob),replace=True)
                if len(np.unique(ob[idx]))==2:boot.append(auc_score(s[idx],ob[idx]))
            ci_lo,ci_hi=np.percentile(boot,[2.5,97.5]);k=5 if self.kfold.currentText()=="5-Fold" else 10;pos=np.where(ob==1)[0];neg=np.where(ob==0)[0];rng.shuffle(pos);rng.shuffle(neg);folds=[np.concatenate([pos[i::k],neg[i::k]]) for i in range(k)];fold_auc=[auc_score(s[f],ob[f]) for f in folds if len(np.unique(ob[f]))==2]
            self.metrics={"ROC-AUC":trapz(tpr,fpr),"ROC-AUC CI Low":float(ci_lo),"ROC-AUC CI High":float(ci_hi),f"{k}-Fold AUC Mean":float(np.mean(fold_auc)),f"{k}-Fold AUC SD":float(np.std(fold_auc)),"PR-AUC":trapz(prec,rec),"Accuracy":acc,"Balanced Accuracy":(se+sp)/2,"Sensitivity":se,"Specificity":sp,"Precision":pr,"NPV":npv,"F1-Score":f1,"Kappa":(acc-pe)/(1-pe) if pe!=1 else 0,"MCC":(tp*tn-fp*fn)/den,"TSS":se+sp-1,"FPR":fp/(fp+tn) if fp+tn else 0,"FNR":fn/(fn+tp) if fn+tp else 0,"Brier Score":float(np.mean((prob-ob)**2)),"Log Loss":float(-np.mean(ob*np.log(prob)+(1-ob)*np.log(1-prob))),"RMSE":float(np.sqrt(np.mean((prob-ob)**2))),"MAE":float(np.mean(np.abs(prob-ob))),"Correlation":float(np.corrcoef(prob,ob)[0,1])}
            self.status.setText(f"Result: ROC-AUC = {self.metrics['ROC-AUC']:.3f} (95% CI: {ci_lo:.3f}-{ci_hi:.3f}) | {k}-Fold AUC = {np.mean(fold_auc):.3f} ± {np.std(fold_auc):.3f} | "+" | ".join(f"{a}: {b:.3f}" for a,b in self.metrics.items()))
            win=ValidationChartWindow(self.metrics,(fpr,tpr),(rec,prec),(tp,fp,fn,tn),(s,ob,prob),self);self.windows.append(win);win.show()
        except Exception as e:QMessageBox.warning(self,"Validation Error",str(e))
    def exp_stats(self):
        if not self.metrics:QMessageBox.warning(self,"Error","Calculate first.");return
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Metric","Value"])
                for k,v in self.metrics.items():w.writerow([k,round(v,4)])
class OverlayWindow(QDialog):
    def __init__(self,names=None,weights=None,parent=None):
        super().__init__(parent);self.cnames=names or[];self.cweights=weights;self.setWindowTitle("GeoMCDM Pro - Overlay Analysis");self.resize(950,720);self.files=[];self.rules={};self.fuzzy={};self.saved={};self.windows=[];self.undo_stack=[];self.constraint=None;self.cmask=None;self.outpath=None;self.result=None;self.scores=None;self.basew=None;self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(lambda:self.run_overlay(self.slider.value()));outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();lay=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc);lay.addWidget(title_label("GeoMCDM Pro  |  Weighted Overlay Analysis"));lay.addWidget(subtitle_label("Workflow:  1 Upload   •   2 Reclassify   •   3 Weight   •   4 Constraint   •   5 Create Map"));r=QHBoxLayout()
        for txt,fn in[("1. Upload Raster Files",self.upload),("Save Project",self.save_proj),("Load Project",self.load_proj)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);self.table=QTableWidget();lay.addWidget(self.table);r=QHBoxLayout()
        for txt,fn in[("2. Reclassify Selected Raster",self.reclass),("Remove Selected Raster",self.remove),("Undo",self.undo)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);r=QHBoxLayout();b=QPushButton("4. Upload Constraint Mask");b.clicked.connect(self.up_constraint);self.clab=QLabel("Constraint: none.");r.addWidget(b);r.addWidget(self.clab);lay.addLayout(r);self.tot=QLabel("Total Weight: 0%");lay.addWidget(self.tot);r=QHBoxLayout();self.outname=QLineEdit("Suitability Map");b=QPushButton("5. Create Overlay Map");b.clicked.connect(lambda:self.run_overlay(0));b2=QPushButton("Export Map (GeoTIFF)");b2.clicked.connect(self.exp_map);r.addWidget(self.outname);r.addWidget(b);r.addWidget(b2);lay.addLayout(r);r=QHBoxLayout()
        for txt,fn in[("View Data & Chart",self.view_data),("Export Data (CSV)",self.exp_data),("Open Validation",self.open_val)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);r=QHBoxLayout();self.unc=QComboBox();self.unc.addItems(["Monte Carlo","Latin Hypercube Sampling","Bootstrap Uncertainty","One-at-a-Time (OAT)","Fuzzy Alpha-Cut"]);self.sims=QSpinBox();self.sims.setRange(10,2000);self.sims.setValue(200);self.var=QSpinBox();self.var.setRange(1,50);self.var.setValue(20);b=QPushButton("Run Uncertainty Analysis");b.clicked.connect(self.run_unc)
        for w in[QLabel("Uncertainty:"),self.unc,QLabel("Simulations:"),self.sims,QLabel("Variation %:"),self.var,b]:r.addWidget(w)
        lay.addLayout(r);r=QHBoxLayout();self.sens=QComboBox();self.slider=QSlider(Qt.Orientation.Horizontal);self.slider.setRange(-25,25);self.slab=QLabel("0%");self.slider.valueChanged.connect(self.instant);r.addWidget(QLabel("Sensitivity:"));r.addWidget(self.sens);r.addWidget(self.slider);r.addWidget(self.slab);lay.addLayout(r);self.status=subtitle_label("Status: Upload rasters.");lay.addWidget(self.status);self.refresh();style(self)
    def push_undo(self):self.undo_stack.append((list(self.files),copy.deepcopy(self.rules),copy.deepcopy(self.fuzzy),dict(self.saved)))
    def undo(self):
        if not self.undo_stack:QMessageBox.information(self,"Undo","Nothing to undo.");return
        self.files,self.rules,self.fuzzy,self.saved=self.undo_stack.pop();self.table.setRowCount(0);self.refresh();self.status.setText("Status: Undo completed.")
    @staticmethod
    def values(p):
        ds=gdal.Open(p);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
        if nd is not None:a[a==nd]=np.nan
        v=a[np.isfinite(a)];return v[np.linspace(0,len(v)-1,20000).astype(int)] if len(v)>20000 else v
    def check_rasters(self):
        if len(self.files)<2:return True
        ref=gdal.Open(self.files[0]);rgt=ref.GetGeoTransform();problems=[]
        for p in self.files[1:]:
            ds=gdal.Open(p);gt=ds.GetGeoTransform()
            if ds.GetProjection()!=ref.GetProjection():problems.append(os.path.basename(p)+": different CRS")
            if abs(abs(gt[1])-abs(rgt[1]))>1e-9 or abs(abs(gt[5])-abs(rgt[5]))>1e-9:problems.append(os.path.basename(p)+f": different cell size ({abs(gt[1]):.6f} x {abs(gt[5]):.6f}, reference {abs(rgt[1]):.6f} x {abs(rgt[5]):.6f})")
            if (ds.RasterXSize,ds.RasterYSize)!=(ref.RasterXSize,ref.RasterYSize):problems.append(os.path.basename(p)+f": different size/extent ({ds.RasterXSize} x {ds.RasterYSize}, reference {ref.RasterXSize} x {ref.RasterYSize})")
        if problems:
            ans=QMessageBox.question(self,"CRS / Resolution Warning","Warning:\n"+"\n".join(problems)+"\n\nPlugin will align rasters to first raster. Continue?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            return ans==QMessageBox.StandardButton.Yes
        return True
    def upload(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Select Rasters","","Raster Files (*.tif *.tiff *.img *.asc);;All Files (*)")
        for p in paths:
            if p not in self.files:
                self.files.append(p);v=self.values(p);lo,hi=float(v.min()),float(v.max());step=(hi-lo)/5 if hi>lo else 1;self.rules[p]=[(lo+i*step,lo+(i+1)*step,i+1) for i in range(5)];self.fuzzy[p]=None
                if self.cweights is not None:
                    for n,w in zip(self.cnames,self.cweights):
                        if n.lower() in os.path.basename(p).lower():self.saved[p]=f"{float(w)*100:.2f}"
        self.table.setRowCount(0);self.refresh();self.check_rasters()
    def refresh(self):
        for i in range(min(self.table.rowCount(),len(self.files))):
            if self.table.item(i,3):
                try:
                    self.saved[self.files[i]]=str(float(self.table.item(i,3).text()))
                except Exception:
                    self.saved[self.files[i]]=self.saved.get(self.files[i],"0")
        self.table.setColumnCount(5);self.table.setHorizontalHeaderLabels(["Raster File","Cell Size","Size","3. Weight (%)","Reclassification"])
        if not self.files:
            self.table.setRowCount(1);self.table.setItem(0,0,QTableWidgetItem("No raster uploaded yet."));self.table.setSpan(0,0,1,5);return
        self.table.setSpan(0,0,1,1);self.table.setRowCount(len(self.files))
        for i,p in enumerate(self.files):
            ds=gdal.Open(p);gt=ds.GetGeoTransform();self.table.setItem(i,0,QTableWidgetItem(os.path.basename(p)));self.table.setItem(i,1,QTableWidgetItem(f"{abs(gt[1]):.6f} x {abs(gt[5]):.6f}"));self.table.setItem(i,2,QTableWidgetItem(f"{ds.RasterXSize} x {ds.RasterYSize}"));self.table.setItem(i,3,QTableWidgetItem(self.saved.get(p,f"{100/len(self.files):.1f}")));self.table.setItem(i,4,QTableWidgetItem("; ".join(f"{a:.2f}-{b:.2f}:{s:g}" for a,b,s in self.rules[p])))
        self.sens.clear();self.sens.addItems([os.path.basename(p) for p in self.files]);self.update_total()
    def update_total(self):
        t=0
        for i in range(min(self.table.rowCount(),len(self.files))):
            try:
                t+=float(self.table.item(i,3).text())
            except Exception:
                t+=0
        self.tot.setText(f"Total Weight: {t:.1f}% (normalized to 100%)")
    def reclass(self):
        r=self.table.currentRow()
        if r<0 or r>=len(self.files):QMessageBox.warning(self,"Reclassify","Select raster first.");return
        p=self.files[r];w=ReclassifyWindow(os.path.basename(p),self.rules[p],self.values(p),self.fuzzy.get(p),self)
        if w.exec():self.push_undo();self.rules[p]=w.get_rules();self.fuzzy[p]=w.get_fuzzy();self.refresh()
    def remove(self):
        r=self.table.currentRow()
        if 0<=r<len(self.files):
            if QMessageBox.question(self,"Remove","Remove "+os.path.basename(self.files[r])+"?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:self.push_undo();self.files.pop(r);self.table.setRowCount(0);self.refresh()
    def up_constraint(self):
        p,_=QFileDialog.getOpenFileName(self,"Select Constraint","","Raster Files (*.tif *.tiff *.img);;All Files (*)")
        if p:self.constraint=p;self.clab.setText("Constraint: "+os.path.basename(p))
    def aligned(self,p,ref):
        ds=gdal.Open(p)
        if (ds.RasterXSize,ds.RasterYSize)==(ref.RasterXSize,ref.RasterYSize) and ds.GetGeoTransform()==ref.GetGeoTransform():return ds
        gt=ref.GetGeoTransform();bounds=(gt[0],gt[3]+gt[5]*ref.RasterYSize,gt[0]+gt[1]*ref.RasterXSize,gt[3]);return gdal.Warp("",ds,format="MEM",outputBounds=bounds,width=ref.RasterXSize,height=ref.RasterYSize,dstSRS=ref.GetProjection(),resampleAlg="near",dstNodata=np.nan)
    def prepare(self):
        if not self.files:raise ValueError("Upload at least one raster.")
        if not self.check_rasters():raise ValueError("Cancelled. Please fix CRS / resolution first.")
        self.ref=gdal.Open(self.files[0]);self.scores=[];weights=[];self.valid=None
        for i,p in enumerate(self.files):
            ds=self.aligned(p,self.ref);a=ds.GetRasterBand(1).ReadAsArray().astype(np.float32);nd=ds.GetRasterBand(1).GetNoDataValue()
            if nd is not None:a[a==nd]=np.nan
            v=np.isfinite(a);self.valid=v if self.valid is None else self.valid&v
            if self.fuzzy.get(p):
                f=self.fuzzy[p];score=(1+4*fuzzy_mem(a,f["type"],f["direction"],f["low"],f["high"])).astype(np.float32)
            else:
                score=np.zeros(a.shape,np.float32)
                for lo,hi,s in sorted(self.rules[p]):score[(a>=lo)&(a<=hi)]=s
            self.scores.append(score);weights.append(float(self.table.item(i,3).text()))
        weights=np.array(weights,float);self.basew=weights/weights.sum();self.cmask=np.zeros(self.scores[0].shape,bool)
        if self.constraint:
            ds=self.aligned(self.constraint,self.ref);a=ds.GetRasterBand(1).ReadAsArray();self.cmask=np.isfinite(a)&(a>0)
    def weighted(self,w):
        out=np.zeros(self.scores[0].shape,np.float32)
        for a,ww in zip(self.scores,w):out+=a*ww
        out[~self.valid]=0;out[self.cmask]=0;return out
    def run_overlay(self,change):
        try:
            if change==0 or self.scores is None:self.prepare()
            w=self.basew.copy()
            if change!=0 and len(w)>1:
                f=self.sens.currentIndex();w[f]=self.basew[f]*(1+change/100);o=[j for j in range(len(w)) if j!=f]
                for j in o:w[j]=self.basew[j]/self.basew[o].sum()*(1-w[f])
            self.result=self.weighted(w);self.outpath=self.add_layer(self.result,self.outname.text() or "Suitability Map",True);self.status.setText("Status: Map created and visible in QGIS.")
        except Exception as e:QMessageBox.warning(self,"Overlay Error",str(e))
    def run_unc(self):
        try:
            self.prepare();method=self.unc.currentText();var=self.var.value()/100;rng=np.random.default_rng(42);sims=self.sims.value();sm=np.zeros(self.scores[0].shape);sq=np.zeros(self.scores[0].shape);hi=np.zeros(self.scores[0].shape);lhs=np.zeros((sims,len(self.basew)))
            for j in range(len(self.basew)):lhs[:,j]=(rng.permutation(sims)+rng.random(sims))/sims
            prog=QProgressDialog("Running "+method,"Cancel",0,sims,self);prog.setWindowModality(Qt.WindowModality.WindowModal);done=0
            for s in range(sims):
                if prog.wasCanceled():break
                if method=="Monte Carlo":w=self.basew*np.clip(rng.normal(1,var,len(self.basew)),.05,None)
                elif method=="Latin Hypercube Sampling":w=self.basew*(1-var+2*var*lhs[s])
                elif method=="Bootstrap Uncertainty":w=rng.dirichlet(self.basew*max(5,int(100*(1-var)))+.1)
                elif method=="One-at-a-Time (OAT)":
                    w=self.basew.copy();j=s%len(w);w[j]*=(1+var) if (s//len(w))%2==0 else (1-var)
                else:w=self.basew*(1-var/2+var*rng.random(len(self.basew)))
                w=w/w.sum();r=self.weighted(w);sm+=r;sq+=r.astype(float)**2;hi+=(r>3);done+=1;prog.setValue(done);QApplication.processEvents()
            if done:
                self.add_layer((sm/done).astype(np.float32),method+" Mean",True);self.add_layer(np.sqrt(np.maximum(sq/done-(sm/done)**2,0)).astype(np.float32),method+" SD",False);self.add_layer((hi/done*100).astype(np.float32),method+" Probability High (%)",False);self.status.setText(f"Status: {method} complete, {done} simulations.")
        except Exception as e:QMessageBox.warning(self,"Uncertainty Error",str(e))
    def rows(self):
        gt=self.ref.GetGeoTransform();cell=abs(gt[1]*gt[5])/1e6;out=[];total=0
        for i in range(5):
            cnt=int(np.sum((self.result>i)&(self.result<=i+1)));total+=cnt*cell;out.append([i+1,LABELS[i],cnt,round(cnt*cell,4),0])
        for r in out:r[4]=round(r[3]/total*100,2) if total else 0
        return out
    def view_data(self):
        w=ResultWindow(self.rows(),self);self.windows.append(w);w.show()
    def exp_data(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Class","Suitability","Pixel Count","Area (km2)","Area (%)"]);w.writerows(self.rows())
    def open_val(self):
        if self.result is None:QMessageBox.warning(self,"Validation","Create map first.");return
        w=ValidationWindow(self.result,self.ref.GetGeoTransform(),self.ref.GetProjection(),self);self.windows.append(w);w.show()
    def save_proj(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","GeoMCDM Project (*.geomcdm.json)")
        if p:
            with open(p,"w",encoding="utf-8") as f:json.dump({"files":self.files,"rules":self.rules,"weights":self.saved},f,indent=2)
    def load_proj(self):
        p,_=QFileDialog.getOpenFileName(self,"Load","","GeoMCDM Project (*.geomcdm.json)")
        if p:
            with open(p,encoding="utf-8") as f:pr=json.load(f)
            self.files=[x for x in pr["files"] if os.path.exists(x)];self.rules={x:[tuple(r) for r in pr["rules"][x]] for x in self.files};self.fuzzy={x:None for x in self.files};self.saved=pr.get("weights",{});self.table.setRowCount(0);self.refresh()
    def add_layer(self,result,name,discrete=True):
        p=os.path.join(tempfile.gettempdir(),f"geomcdm_{int(time.time()*1000)}.tif");out=gdal.GetDriverByName("GTiff").Create(p,result.shape[1],result.shape[0],1,gdal.GDT_Float32);out.SetGeoTransform(self.ref.GetGeoTransform());out.SetProjection(self.ref.GetProjection());band=out.GetRasterBand(1);a=result.copy();a[a<=0]=-9999;band.WriteArray(a);band.SetNoDataValue(-9999);out=None
        for lyr in list(QgsProject.instance().mapLayers().values()):
            if lyr.name()==name:QgsProject.instance().removeMapLayer(lyr.id())
        layer=QgsRasterLayer(p,name);QgsProject.instance().addMapLayer(layer)
        if discrete:
            items=[QgsColorRampShader.ColorRampItem(i+1,QColor(COLOURS[i]),LABELS[i]) for i in range(5)];sh=QgsRasterShader();ramp=QgsColorRampShader();ramp.setColorRampType(QgsColorRampShader.Type.Discrete);ramp.setColorRampItemList(items);sh.setRasterShaderFunction(ramp);layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(),1,sh))
        return p
    def instant(self,v):
        self.slab.setText(f"{int(round(v/5)*5):+d}%")
        if self.scores is not None:self.timer.start(500)
    def exp_map(self):
        p,_=QFileDialog.getSaveFileName(self,"Save Map","","GeoTIFF (*.tif)")
        if p and self.outpath:gdal.GetDriverByName("GTiff").CreateCopy(p,gdal.Open(self.outpath))
class WeightResultWindow(QDialog):
    def __init__(self,tech,names,weights,extra,parent=None):
        super().__init__(parent);self.tech=tech;self.names=names;self.weights=weights;self.windows=[];self.setWindowTitle(tech+" - Weight Result");self.resize(720,540);lay=QVBoxLayout(self);lay.addWidget(title_label(tech+"  |  Weight Result"));lay.addWidget(subtitle_label(extra));o=np.argsort(-weights);self.rows=[[r+1,names[i],f"{weights[i]:.4f}",f"{weights[i]*100:.2f}%"] for r,i in enumerate(o)];t=QTableWidget(len(self.rows),4);t.setHorizontalHeaderLabels(["Rank","Criterion","Weight","Weight (%)"])
        for i,r in enumerate(self.rows):
            for j,v in enumerate(r):t.setItem(i,j,QTableWidgetItem(str(v)))
        lay.addWidget(t);r=QHBoxLayout()
        for txt,fn in[("View Weight Chart",self.chart),("Export Weight Table (CSV)",self.exp)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);b=QPushButton("Proceed to Overlay Analysis");b.clicked.connect(self.overlay);lay.addWidget(b);style(self)
    def chart(self):w=ChartWindow(self.tech,self.names,self.weights,self);self.windows.append(w);w.show()
    def exp(self):
        p,_=QFileDialog.getSaveFileName(self,"Save","","CSV File (*.csv)")
        if p:
            with open(p,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Rank","Criterion","Weight","Weight (%)"]);w.writerows(self.rows)
    def overlay(self):w=OverlayWindow(self.names,self.weights,self);self.windows.append(w);w.show()
class GeoMCDMProDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle("GeoMCDM Pro");self.resize(980,680);self.windows=[];self.names=[];outer=QVBoxLayout(self);sc=QScrollArea();sc.setWidgetResizable(True);box=QWidget();lay=QVBoxLayout(box);sc.setWidget(box);outer.addWidget(sc);lay.addWidget(title_label("GeoMCDM Pro"));lay.addWidget(subtitle_label("43 MCDM Techniques  •  Weighted Overlay  •  Uncertainty Analysis  •  Model Validation"));top=QHBoxLayout()
        for txt,fn in[("Part 1: MCDM Weight Calculation",self.focus1),("Part 2: Overlay Analysis (Direct Use)",self.open_overlay),("Part 3: Model Validation",self.open_val)]:
            b=QPushButton(txt);b.clicked.connect(fn);top.addWidget(b)
        lay.addLayout(top);lay.addWidget(QLabel("<b>Criteria Names (separated by commas)</b>"));self.txt=QLineEdit("Slope,Rainfall,Soil,LULC,DEM,Topography");lay.addWidget(self.txt);r=QHBoxLayout();self.type_combo=QComboBox();self.type_combo.addItems(list(GROUPS.keys()));self.combo=QComboBox();self.type_combo.currentTextChanged.connect(self.update_list);self.combo.currentTextChanged.connect(self.create_input);r.addWidget(QLabel("Technique Type:"));r.addWidget(self.type_combo);r.addWidget(QLabel("Technique:"));r.addWidget(self.combo);lay.addLayout(r);self.info=subtitle_label("");lay.addWidget(self.info);b=QPushButton("Create Input Table");b.clicked.connect(self.create_input);lay.addWidget(b);self.table=QTableWidget();lay.addWidget(self.table);r=QHBoxLayout()
        for txt,fn in[("Calculate Weight",self.calculate),("Sensitivity Analysis",self.sensitivity)]:
            b=QPushButton(txt);b.clicked.connect(fn);r.addWidget(b)
        lay.addLayout(r);self.update_list();style(self)
    def focus1(self):self.txt.setFocus();self.txt.selectAll()
    def open_overlay(self):w=OverlayWindow(None,None,self);self.windows.append(w);w.show()
    def open_val(self):w=ValidationWindow(None,None,None,self);self.windows.append(w);w.show()
    def tech_type(self,t):
        for g,items in GROUPS.items():
            if t in items:return g
        return list(GROUPS.keys())[0]
    def update_list(self):
        self.combo.blockSignals(True);self.combo.clear();self.combo.addItems(GROUPS[self.type_combo.currentText()]);self.combo.blockSignals(False);self.create_input()
    def setup(self):
        t=self.combo.currentText();self.names=[x.strip() for x in self.txt.text().split(",") if x.strip()];n=len(self.names)
        if n<2:raise ValueError("Enter at least 2 criteria.")
        self.info.setText(f"<b>{t}</b> [{self.tech_type(t)}]<br><b>Methodology:</b> {METHOD.get(t,'')}")
        if t in["AHP","Fuzzy AHP","ANP","Eigenvector Method","LLSM","Thurstone Pairwise"]:return self.names,[[1]*n for _ in range(n)]
        if t=="DEMATEL":return self.names,[[0 if i==j else 1 for j in range(n)] for i in range(n)]
        if t=="MIF":return["Major Influence","Minor Influence"],[[2,1] for _ in range(n)]
        if t in["SWARA","PIPRECIA","DIBR Method"]:return["Rank","Comparative Importance"],[[i+1,0 if i==0 else .2] for i in range(n)]
        if t=="FUCOM":return["Rank","Comparative Priority (Phi)"],[[i+1,1 if i==0 else 1.2] for i in range(n)]
        if t=="LBWA":return["Level","Influence Value"],[[1,.5] for _ in range(n)]
        if t in["ROC","Rank Sum","Rank Reciprocal","Rank Exponent","OPA Method","RANCOM Method"]:return["Rank"],[[i+1] for i in range(n)]
        if t=="Point Allocation":return["Allocated Points"],[[round(100/n,1)] for _ in range(n)]
        if t in GROUPS["Objective Techniques (Data Based)"]:return["Alternative 1","Alternative 2","Alternative 3","Alternative 4","Alternative 5"],[[10+i*3,12+i*2,15+i*4,11+i,14+i*3] for i in range(n)]
        return["Importance Score"],[[100-i*10] for i in range(n)]
    def create_input(self):
        try:
            cols,data=self.setup()
        except Exception as e:
            QMessageBox.warning(self,"Input Error",str(e));return
        self.table.setRowCount(len(self.names));self.table.setColumnCount(len(cols));self.table.setHorizontalHeaderLabels(cols);self.table.setVerticalHeaderLabels(self.names)
        for i in range(len(self.names)):
            for j in range(len(cols)):self.table.setItem(i,j,QTableWidgetItem(str(data[i][j])))
    def cell(self,i,j):return float(self.table.item(i,j).text())
    def matrix(self):
        n=len(self.names);m=np.ones((n,n))
        for i in range(n):
            for j in range(n):
                if i<j:
                    v=self.cell(i,j);m[i,j]=v;m[j,i]=1/v
        return m
    def column(self,j):return np.array([self.cell(i,j) for i in range(len(self.names))],float)
    def ranks(self,r):
        if sorted(r.astype(int).tolist())!=list(range(1,len(self.names)+1)):raise ValueError("Ranks must be 1 to n, each once.")
    def calculate_weights(self):
        t=self.combo.currentText();n=len(self.names);extra=self.tech_type(t)
        if t in["AHP","Eigenvector Method"]:
            m=self.matrix();vals,vecs=np.linalg.eig(m);w=norm(vecs[:,vals.argmax()].real)
            if t=="AHP":
                ci=(max(vals.real)-n)/(n-1) if n>1 else 0;ri={3:.58,4:.9,5:1.12,6:1.24,7:1.32,8:1.41,9:1.45,10:1.49}.get(n,1.49);cr=ci/ri;extra+=f" | Consistency Ratio = {cr:.3f}"+(" (Acceptable)" if cr<.1 else " (WARNING: Inconsistent, revise comparison)")
        elif t=="LLSM":w=norm(np.exp(np.mean(np.log(self.matrix()),1)))
        elif t=="Thurstone Pairwise":
            m=self.matrix();w=norm(np.mean(m/m.sum(0),1))
        elif t=="DEMATEL":
            m=np.array([[self.cell(i,j) for j in range(n)] for i in range(n)],float);np.fill_diagonal(m,0);nm=m/max(m.sum(1).max(),m.sum(0).max());total=nm@np.linalg.inv(np.eye(n)-nm+1e-9*np.eye(n));w=norm(total.sum(1)+total.sum(0))
        elif t=="Fuzzy AHP":
            m=self.matrix();fz=np.zeros((n,n,3))
            for i in range(n):
                for j in range(n):
                    v=m[i,j];fz[i,j]=[max(v-1,1/9),v,min(v+1,9)] if v>=1 else[1/min(1/v+1,9),v,1/max(1/v-1,1)]
            rs=fz.sum(1);tot=rs.sum(0);ext=np.column_stack([rs[:,0]/tot[2],rs[:,1]/tot[1],rs[:,2]/tot[0]]);deg=np.ones(n)
            for i in range(n):
                for j in range(n):
                    if i!=j:
                        a1,b1,c1=ext[i];a2,b2,c2=ext[j];deg[i]=min(deg[i],1 if b1>=b2 else 0 if a2>=c1 else(a2-c1)/((b1-c1)-(b2-a2)))
            w=norm(deg if deg.sum() else ext[:,1])
        elif t=="MIF":w=norm(self.column(0)+self.column(1)*.5)
        elif t in["SWARA","PIPRECIA","FUCOM","DIBR Method"]:
            rank,val=self.column(0),self.column(1);self.ranks(rank);o=np.argsort(rank);q=np.ones(n)
            for k in range(1,n):
                if t in["SWARA","DIBR Method"]:q[o[k]]=q[o[k-1]]/(1+val[o[k]])
                elif t=="PIPRECIA":q[o[k]]=q[o[k-1]]/(2-val[o[k]])
                else:q[o[k]]=q[o[k-1]]/val[o[k]]
            w=norm(q)
        elif t=="LBWA":
            level,inf=self.column(0),self.column(1);w=norm(int(level.max())/(level+inf))
        elif t=="ANP":
            m=self.matrix();sup=m/m.sum(0);w=norm(np.linalg.matrix_power(sup,50).mean(1))
        elif t in GROUPS["Objective Techniques (Data Based)"]:
            d=np.array([[self.cell(i,j) for j in range(5)] for i in range(n)],float);w=objective(t,d)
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
        elif t=="Point Allocation":w=norm(self.column(0))
        elif t=="LMAW Method":w=norm(np.log(self.column(0)+1))
        else:w=norm(self.column(0))
        return w,extra
    def calculate(self):
        try:
            w,extra=self.calculate_weights();win=WeightResultWindow(self.combo.currentText(),self.names,w,extra,self);self.windows.append(win);win.show()
        except Exception as e:QMessageBox.warning(self,"Calculation Error",str(e))
    def sensitivity(self):
        try:
            w,_=self.calculate_weights();changes=[-25,-20,-15,-10,-5,0,5,10,15,20,25];rows=[[name,f"{w[i]*100:.2f}%"]+[f"{w[i]*(1+c/100)*100:.2f}%" for c in changes] for i,name in enumerate(self.names)];tw=TableWindow("Sensitivity Analysis",["Criterion","Base"]+[f"{c:+d}%" for c in changes],rows,self);sw=SensitivityWindow(self.combo.currentText(),self.names,w,self);self.windows+=[tw,sw];tw.show();sw.show()
        except Exception as e:QMessageBox.warning(self,"Sensitivity Error",str(e))
