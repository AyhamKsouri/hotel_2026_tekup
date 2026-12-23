"""Génère les diagrammes UML (SVG) du projet Grand Hôtel : cas d'utilisation global + classes."""
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

FONT = "Segoe UI, Arial, Helvetica, sans-serif"
INK = "#1f2430"
RED = "#A80036"
FILL = "#FEFECE"
PLAN_FILL = "#F3F4F6"
PLAN_INK = "#6B7280"
ENUM_FILL = "#E8F5E9"
PKG_FILL = "#FBFBFE"


def t(x, y, s, size=13, anchor="middle", weight="normal", style="normal", fill=INK, halo=False):
    h = ' stroke="#ffffff" stroke-width="4" paint-order="stroke" stroke-linejoin="round"' if halo else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" font-style="{style}" fill="{fill}"{h}>{escape(s)}</text>')


def svg(w, h, layers, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<title>{escape(title)}</title><rect width="{w}" height="{h}" fill="#ffffff"/>'
            '<defs>'
            '<marker id="open" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="12" markerHeight="12" '
            f'orient="auto"><path d="M1,1 L11,6 L1,11" fill="none" stroke="{INK}" stroke-width="1.4"/></marker>'
            '<marker id="tri" viewBox="0 0 16 16" refX="15" refY="8" markerWidth="16" markerHeight="16" '
            f'orient="auto"><path d="M1,1 L15,8 L1,15 Z" fill="#ffffff" stroke="{INK}" stroke-width="1.4"/></marker>'
            '</defs>' + "".join(x for layer in layers for x in layer) + '</svg>')


# =====================================================================================================
# 1. DIAGRAMME DE CAS D'UTILISATION GLOBAL
# =====================================================================================================
class UC:
    def __init__(self):
        self.bg, self.lines, self.shapes, self.top = [], [], [], []

    def actor(self, x, y, name):
        s = f'stroke="{INK}" stroke-width="2"'
        self.shapes += [f'<circle cx="{x}" cy="{y}" r="11" fill="#ffffff" {s}/>',
                        f'<line x1="{x}" y1="{y+11}" x2="{x}" y2="{y+42}" {s}/>',
                        f'<line x1="{x-20}" y1="{y+22}" x2="{x+20}" y2="{y+22}" {s}/>',
                        f'<line x1="{x}" y1="{y+42}" x2="{x-16}" y2="{y+66}" {s}/>',
                        f'<line x1="{x}" y1="{y+42}" x2="{x+16}" y2="{y+66}" {s}/>',
                        t(x, y + 86, name, 14, weight="600", halo=True)]
        return {"x": x, "y": y, "hand": (x, y + 22)}

    def uc(self, x, y, label, planned=False, rx=140, ry=26):
        if planned:
            self.shapes.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{PLAN_FILL}" '
                               f'stroke="{PLAN_INK}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        else:
            self.shapes.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{FILL}" stroke="{RED}" '
                               f'stroke-width="1.5"/>')
        lines = label.split("\n")
        y0 = y - (len(lines) - 1) * 8 + 4.5
        for i, ln in enumerate(lines):
            self.shapes.append(t(x, y0 + i * 16, ln, 13, style="italic" if planned else "normal",
                                 fill=PLAN_INK if planned else INK))
        return {"x": x, "y": y, "rx": rx, "ry": ry}

    @staticmethod
    def edge(u, px, py):
        dx, dy = px - u["x"], py - u["y"]
        k = 1 / math.sqrt((dx / u["rx"]) ** 2 + (dy / u["ry"]) ** 2)
        return u["x"] + dx * k, u["y"] + dy * k

    def assoc(self, a, u):
        """Trait acteur -> extrémité de l'ellipse la plus proche (ne traverse jamais une autre ellipse)."""
        hx, hy = a["hand"]
        side = 1 if u["x"] > hx else -1
        sx = hx + 20 * side
        ex = u["x"] - u["rx"] * side
        self.lines.append(f'<line x1="{sx}" y1="{hy}" x2="{ex:.1f}" y2="{u["y"]}" stroke="{INK}" stroke-width="1.2"/>')

    def dep(self, src, dst, kind, lx=0, ly=-7):
        x1, y1 = self.edge(src, dst["x"], dst["y"])
        x2, y2 = self.edge(dst, src["x"], src["y"])
        self.lines.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{INK}" '
                          f'stroke-width="1.2" stroke-dasharray="6 4" marker-end="url(#open)"/>')
        self.top.append(t((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, f"«{kind}»", 12, style="italic",
                          fill="#374151", halo=True))

    def package(self, x1, y1, x2, y2, name):
        self.bg.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="10" fill="{PKG_FILL}" '
                       f'stroke="#9CA3AF" stroke-width="1.2"/>')
        self.bg.append(t(x1 + 14, y1 + 22, name, 14, anchor="start", weight="700", fill="#374151"))


def use_case_diagram():
    W, H = 2000, 2080
    d = UC()
    d.bg.append(t(W / 2, 40, "Diagramme de cas d'utilisation global — Système de gestion d'hôtel (Grand Hôtel)",
                  22, weight="700"))
    BX1, BY1, BX2, BY2 = 270, 205, 1730, 2015
    d.bg.append(f'<rect x="{BX1}" y="{BY1}" width="{BX2-BX1}" height="{BY2-BY1}" fill="#ffffff" stroke="{INK}" '
                f'stroke-width="2"/>')
    d.bg.append(t(BX1 + 16, BY1 + 26, "Système de gestion d'hôtel", 16, anchor="start", weight="700"))
    d.package(295, 245, 995, 440, "Authentification")
    d.package(295, 460, 995, 1250, "Espace client")
    d.package(295, 1270, 995, 1715, "Ménage")
    d.package(1005, 245, 1710, 920, "Administration")
    d.package(1005, 940, 1710, 1500, "Réception (par hôtel)")
    d.package(1005, 1520, 1710, 1745, "Cuisine")
    d.package(1005, 1765, 1710, 2000, "Ressources humaines (par hôtel)")
    d.package(295, 1735, 995, 2000, "Espace personnel (tout employé)")
    L, R = 470, 830
    L2, R2 = 1180, 1540

    util = d.actor(130, 300, "Utilisateur")
    client = d.actor(130, 790, "Client")
    agent = d.actor(130, 1450, "Agent de nettoyage")
    admin = d.actor(1800, 540, "Administrateur")
    recep = d.actor(1860, 1170, "Réceptionniste")
    chef = d.actor(1920, 1600, "Chef cuisinier")
    rh = d.actor(1860, 1880, "Responsable RH")
    employe = d.actor(130, 1870, "Employé d'hôtel")

    g = f'stroke="{INK}" stroke-width="1.4" fill="none"'
    BUS_Y, BUS_X = 160, 40
    d.lines.append(f'<polyline points="{BUS_X},{employe["y"]+22} {BUS_X},{BUS_Y} 1920,{BUS_Y}" {g}/>')
    for a in (client, agent, employe):
        d.lines.append(f'<line x1="{a["x"]-20}" y1="{a["y"]+22}" x2="{BUS_X}" y2="{a["y"]+22}" {g}/>')
    for a in (admin, recep, chef, rh):
        d.lines.append(f'<line x1="{a["x"]}" y1="{a["y"]-11}" x2="{a["x"]}" y2="{BUS_Y}" {g}/>')
    d.lines.append(f'<line x1="{BUS_X}" y1="{util["y"]+22}" x2="{util["x"]-22}" y2="{util["y"]+22}" {g} '
                   'marker-end="url(#tri)"/>')
    d.top.append(t(BUS_X + 8, BUS_Y - 8, "généralisation : chaque acteur est un Utilisateur", 12, anchor="start",
                   style="italic", fill="#4B5563"))

    # authentification
    auth = d.uc(L, 300, "Se connecter (connexion\nunique, e-mail ou CIN)")
    reset = d.uc(R, 300, "Réinitialiser le mot\nde passe (code e-mail)")
    notif = d.uc(L, 385, "Notifications et\nmodifier mon compte")
    d.assoc(util, auth)
    d.assoc(util, notif)
    d.dep(reset, auth, "extend")

    # client
    cl = [d.uc(L, 515, "Créer un compte"),
          d.uc(L, 590, "Consulter les hôtels, chambres,\néquipements (sans compte)"),
          d.uc(L, 665, "Réserver des chambres"),
          d.uc(L, 740, "Annuler une réservation"),
          d.uc(L, 815, "Consulter l'historique\net les factures"),
          d.uc(L, 890, "Consulter le menu du jour"),
          d.uc(L, 965, "Consulter les événements\n(page publique)"),
          d.uc(L, 1110, "Recevoir un bracelet\ngénéré par IA", planned=True),
          d.uc(L, 1190, "Donner un avis\naprès le séjour", planned=True)]
    for u in cl:
        d.assoc(client, u)
    prix = d.uc(R, 560, "Calculer le prix\ndu séjour")
    payer = d.uc(R, 665, "Payer en ligne", planned=True)
    promo = d.uc(R, 750, "Appliquer une\npromotion", planned=True)
    imprim = d.uc(R, 845, "Imprimer une facture")
    d.dep(cl[2], prix, "include", ly=-10)
    d.dep(payer, cl[2], "extend")
    d.dep(promo, cl[2], "extend", ly=16)
    d.dep(imprim, cl[4], "extend")

    # ménage
    me = [d.uc(L, 1335, "Consulter les chambres\nà nettoyer"),
          d.uc(L, 1420, "Marquer une chambre\ncomme nettoyée"),
          d.uc(L, 1505, "Consulter les chambres\ndéjà nettoyées"),
          d.uc(L, 1590, "Recevoir les rappels\nà l'heure prévue")]
    for u in me:
        d.assoc(agent, u)
    dispo = d.uc(R, 1420, "Rendre la chambre\ndisponible")
    d.dep(me[1], dispo, "include")

    # administration
    ys = [295 + i * 57 for i in range(11)]
    ad = [d.uc(R2, ys[0], "Créer un hôtel\n(assistant en 3 étapes)", ry=24),
          d.uc(R2, ys[1], "Modifier chambres, prix,\néquipements, formules", ry=24),
          d.uc(R2, ys[2], "Nommer le RH, superviser\nle personnel et la paie", ry=24),
          d.uc(R2, ys[3], "Gérer les événements", ry=24),
          d.uc(R2, ys[4], "Consulter le tableau de bord\n(indicateurs)", ry=24),
          d.uc(R2, ys[5], "Gérer les promotions", planned=True, ry=24),
          d.uc(R2, ys[6], "Consulter les statistiques\n(occupation, revenus)", planned=True, ry=24),
          d.uc(R2, ys[7], "Consulter le tableau\ndes chambres", ry=24),
          d.uc(R2, ys[8], "Gérer le stock\nd'équipements", planned=True, ry=24),
          d.uc(R2, ys[9], "Modérer les avis", planned=True, ry=24),
          d.uc(R2, ys[10], "Consulter la prévision\nd'occupation (ML)", planned=True, ry=24)]
    for u in ad:
        d.assoc(admin, u)
    d.dep(ad[0], d.uc(L2, ys[0], "Configurer services,\nformules et tarifs", ry=24), "include")
    d.dep(d.uc(L2, ys[2], "Agir à la place du RH\n(hôtel sans RH)", ry=24), ad[2], "extend")
    d.dep(d.uc(L2, ys[8], "Recevoir une alerte\nde stock bas", planned=True, ry=24), ad[8], "extend")
    d.dep(ad[10], d.uc(L2, ys[10], "Entraîner les modèles\n(RF, XGBoost, Prophet)", planned=True, ry=24),
          "include")

    # réception
    ry_ = [985 + i * 54 for i in range(10)]
    re = [d.uc(R2, ry_[0], "Confirmer une demande\nde réservation", ry=23),
          d.uc(R2, ry_[1], "Réserver au comptoir", ry=23),
          d.uc(R2, ry_[2], "Refuser une demande\nde réservation", ry=23),
          d.uc(R2, ry_[3], "Effectuer le check-in /\ncheck-out", ry=23),
          d.uc(R2, ry_[4], "Gérer les réservations\n(modifier, annuler)", ry=23),
          d.uc(R2, ry_[5], "Consulter le calendrier\ndes chambres", ry=23),
          d.uc(R2, ry_[6], "Gérer le statut\ndes chambres", ry=23),
          d.uc(R2, ry_[7], "Gérer les profils clients", ry=23),
          d.uc(R2, ry_[8], "Gérer les factures\n(encaisser, imprimer)", ry=23),
          d.uc(R2, ry_[9], "Planifier un nettoyage", ry=23)]
    for u in re:
        d.assoc(recep, u)
    fact = d.uc(L2, (ry_[0] + ry_[1]) / 2, "Générer les factures", ry=23)
    d.dep(re[0], fact, "include", ly=-6)
    d.dep(re[1], fact, "include", ly=16)
    d.dep(re[3], d.uc(L2, ry_[3] + 27, "Envoyer la chambre\nau nettoyage", ry=23), "include", ly=16)
    d.dep(d.uc(L2, ry_[5] + 10, "Déclarer un client\nabsent (no-show)", ry=23), re[3], "extend")

    # cuisine
    cu = [d.uc(R2, 1570, "Gérer le menu du jour"),
          d.uc(R2, 1630, "Planifier le menu\nde la semaine"),
          d.uc(R2, 1695, "Gérer le stock alimentaire")]
    for u in cu:
        d.assoc(chef, u)
    d.dep(d.uc(L2, 1695, "Imprimer la liste\nde courses"), cu[2], "extend")
    d.dep(d.uc(L2, 1630, "Reprendre les plats\nde la veille"), cu[1], "extend")

    # ressources humaines (nouveau rôle, rattaché à un hôtel)
    rhu = [d.uc(R2, 1815, "Gérer l'équipe\n(comptes, contrats)", ry=24),
           d.uc(R2, 1885, "Préparer et verser\nla paie du mois", ry=24),
           d.uc(R2, 1955, "Valider les congés", ry=24)]
    for u in rhu:
        d.assoc(rh, u)
    d.dep(rhu[1], d.uc(L2, 1885, "Calculer la CNSS (9,18 %)\net le net à payer", ry=24), "include")
    d.dep(d.uc(L2, 1815, "Désactiver le compte\nd'un employé qui part", ry=24), rhu[0], "extend")
    d.assoc(admin, rhu[0])

    # espace personnel : chaque employé (RH, réception, cuisine, ménage)
    emp = [d.uc(L, 1800, "Demander un congé"), d.uc(L, 1880, "Consulter mes fiches\nde paie"),
           d.uc(L, 1960, "Consulter mon contrat\net mes jours restants")]
    for u in emp:
        d.assoc(employe, u)

    ly = 2055
    d.top.append(f'<ellipse cx="{300}" cy="{ly-5}" rx="28" ry="11" fill="{FILL}" stroke="{RED}" stroke-width="1.5"/>')
    d.top.append(t(338, ly, "implémenté", 13, anchor="start"))
    d.top.append(f'<ellipse cx="{500}" cy="{ly-5}" rx="28" ry="11" fill="{PLAN_FILL}" stroke="{PLAN_INK}" '
                 'stroke-width="1.5" stroke-dasharray="6 4"/>')
    d.top.append(t(538, ly, "à implémenter (sprints 6 à 9)", 13, anchor="start", style="italic", fill=PLAN_INK))
    d.top.append(t(800, ly - 8, "Sans connexion : page d'accueil publique (hôtels du groupe, prix, événements), création d'un compte "
                                "client, réinitialisation du mot de passe.", 12,
                   anchor="start", fill="#4B5563"))
    d.top.append(t(800, ly + 9, "Le personnel (RH, réception, cuisine, ménage) est rattaché à UN hôtel ; le RH gère le personnel de son "
                                "hôtel ; l'administrateur dirige SES hôtels.", 12, anchor="start",
                   fill="#4B5563"))
    return svg(W, H, [d.bg, d.lines, d.shapes, d.top], "Diagramme de cas d'utilisation global")


# =====================================================================================================
# 2. DIAGRAMME DE CLASSES
# =====================================================================================================
LINE_H = 17


class Box:
    def __init__(self, name, x, y, w, attrs=(), methods=(), stereo="", kind="class"):
        self.name, self.x, self.y, self.w = name, x, y, w
        self.attrs, self.methods, self.stereo, self.kind = list(attrs), list(methods), stereo, kind
        self.head = 30 + (15 if stereo else 0)
        self.h = (self.head + 8 + max(1, len(self.attrs)) * LINE_H +
                  (8 + len(self.methods) * LINE_H if self.methods else 0) + 6)

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def r(self):
        return self.x + self.w

    @property
    def b(self):
        return self.y + self.h

    def draw(self, out):
        planned = self.kind == "planned"
        fill = {"planned": PLAN_FILL, "enum": ENUM_FILL}.get(self.kind, FILL)
        stroke = PLAN_INK if planned else ("#2E7D32" if self.kind == "enum" else RED)
        dash = ' stroke-dasharray="7 4"' if planned else ""
        ink = PLAN_INK if planned else INK
        out.append(f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" fill="{fill}" '
                   f'stroke="{stroke}" stroke-width="1.5"{dash}/>')
        yy = self.y + 20
        if self.stereo:
            out.append(t(self.cx, yy, f"«{self.stereo}»", 12, style="italic", fill=ink))
            yy += 16
        out.append(t(self.cx, yy, self.name, 15, weight="700", fill=ink, style="italic" if planned else "normal"))
        sep = self.y + self.head
        out.append(f'<line x1="{self.x}" y1="{sep}" x2="{self.r}" y2="{sep}" stroke="{stroke}"{dash}/>')
        yy = sep + 18
        for a in self.attrs:
            out.append(t(self.x + 9, yy, a, 12.5, anchor="start", fill=ink))
            yy += LINE_H
        if self.methods:
            sep2 = sep + 8 + max(1, len(self.attrs)) * LINE_H
            out.append(f'<line x1="{self.x}" y1="{sep2}" x2="{self.r}" y2="{sep2}" stroke="{stroke}"{dash}/>')
            yy = sep2 + 18
            for m in self.methods:
                out.append(t(self.x + 9, yy, m, 12.5, anchor="start", fill=ink))
                yy += LINE_H


class CD:
    def __init__(self):
        self.lines, self.boxes, self.top = [], [], []

    def rel(self, pts, ma="", mb="", label="", comp=False, planned=False, lab=None, ma_off=(0, 0), mb_off=(0, 0)):
        """pts : points du trait, du côté A (premier) au côté B (dernier). comp : losange plein côté A."""
        color = PLAN_INK if planned else INK
        dash = ' stroke-dasharray="7 4"' if planned else ""
        self.lines.append('<polyline points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) +
                          f'" fill="none" stroke="{color}" stroke-width="1.4"{dash}/>')
        if comp:
            (x1, y1), (x2, y2) = pts[0], pts[1]
            dd = math.hypot(x2 - x1, y2 - y1)
            ux, uy = (x2 - x1) / dd, (y2 - y1) / dd
            px, py = -uy, ux
            poly = [(x1, y1), (x1 + ux * 10 + px * 6, y1 + uy * 10 + py * 6), (x1 + ux * 20, y1 + uy * 20),
                    (x1 + ux * 10 - px * 6, y1 + uy * 10 - py * 6)]
            self.top.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in poly) +
                            f'" fill="{INK}"/>')

        def mult(p, q, text, extra, off):
            if not text:
                return
            dx, dy = q[0] - p[0], q[1] - p[1]
            dd = math.hypot(dx, dy) or 1
            ux, uy = dx / dd, dy / dd
            mx, my = p[0] + ux * (14 + extra) - uy * 12 + off[0], p[1] + uy * (14 + extra) + ux * 12 + off[1]
            self.top.append(t(mx, my + 4, text, 12.5, weight="600", fill=color, halo=True))
        mult(pts[0], pts[1], ma, 14 if comp else 0, ma_off)
        mult(pts[-1], pts[-2], mb, 0, mb_off)
        if label:
            if lab is None:
                i = len(pts) // 2
                (x1, y1), (x2, y2) = pts[i - 1], pts[i]
                lab = ((x1 + x2) / 2, (y1 + y2) / 2 - 7)
            self.top.append(t(lab[0], lab[1], label, 12, style="italic", fill=color, halo=True))


def class_diagram():
    W, H = 2260, 1830
    c = CD()
    c.top.append(t(W / 2, 40, "Diagramme de classes — Système de gestion d'hôtel (Grand Hôtel)", 22, weight="700"))

    notif = Box("Notification", 40, 80, 250, ["- message : String", "- created_at : DateTime", "- is_read : Boolean"])
    user = Box("User", 40, 230, 290,
               ["- cin : String {8 chiffres, unique}", "- nom : String", "- prenom : String", "- telephone : String",
                "- email : String {unique}", "- role : Role", "- is_active : Boolean", "- date_joined : DateTime"],
               ["+ full_name() : String", "+ managed_hotels() : List<Hotel>", "+ hr_hotels() : List<Hotel>"])
    avis = Box("Avis", 40, 760, 250, ["- note : Integer [1..5]", "- commentaire : Text", "- date : DateTime",
                                      "- est_publie : Boolean"], ["+ moderer()"], stereo="à venir", kind="planned")
    # ressources humaines (nouveau) : en bas, reliées à User par un tronc à gauche
    contrat = Box("Contract", 40, 1520, 290,
                  ["- position : String", "- contract_type : TypeContrat", "- start_date : Date",
                   "- end_date : Date [0..1]", "- base_salary : Decimal", "- weekly_hours : Integer",
                   "- annual_leave_days : Integer"], ["+ salary_for(mois) : Decimal", "+ leave_left() : Integer"])
    payslip = Box("Payslip", 380, 1520, 300,
                  ["- month : Date {unique / employé}", "- hotel : Hotel (au moment de la paie)",
                   "- base_salary : Decimal", "- bonus : Decimal", "- overtime : Decimal", "- deductions : Decimal",
                   "- status : {DRAFT, PAID}", "- method : {TRANSFER, CASH, CHEQUE}", "- paid_at : DateTime [0..1]"],
                  ["+ gross() : Decimal", "+ cnss() : Decimal {9,18 %}", "+ net() : Decimal"])
    leave = Box("Leave", 730, 1520, 350,
                ["- kind : {ANNUAL, SICK, UNPAID, OTHER}", "- start : Date", "- end : Date",
                 "- status : {PENDING, APPROVED, REFUSED, CANCELLED}", "- reason : String"], ["+ days() : Integer"])

    promo = Box("Promotion", 420, 80, 260, ["- code : String", "- taux : Decimal", "- date_debut : Date",
                                            "- date_fin : Date"], stereo="à venir", kind="planned")
    booking = Box("Booking", 420, 400, 260,
                  ["- full_name : String", "- booking_type : String", "- persons : Integer",
                   "- children_ages : List<Integer>", "- check_in : Date", "- check_out : Date",
                   "- extras : List<Service>", "- plan : BookingPlan [0..1]", "- total : Decimal",
                   "- created_at : DateTime"])
    reserv = Box("Reservation", 420, 700, 260,
                 ["- check_in : Date", "- check_out : Date", "- status : StatutReservation",
                  "- price_override : Decimal [0..1]", "- created_at : DateTime"],
                 ["+ nights() : Integer", "+ total() : Decimal", "+ clean()"])
    invoice = Box("Invoice", 420, 1000, 260, ["- amount : Decimal", "- status : {UNPAID, PAID}",
                                              "- method : {CASH, CARD, TRANSFER}", "- issued_at : DateTime",
                                              "- paid_at : DateTime [0..1]"])
    paiement = Box("PaiementEnLigne", 420, 1220, 260, ["- montant : Decimal", "- reference : String",
                                                       "- statut : String", "- date : DateTime"],
                   stereo="à venir", kind="planned")

    hotel = Box("Hotel", 790, 80, 300,
                ["- name : String", "- phone : String", "- stars : Integer [1..5]", "- country : String",
                 "- city : String", "- address : String", "- description : Text", "- check_in_from : Time",
                 "- check_out_until : Time", "- count_<type> : Integer", "- price_<type> : Decimal",
                 "- image_<type> : Image", "- completed_step : Integer [0..3]"],
                ["+ total_rooms() : Integer", "+ room_types() : List", "+ min_price() : Decimal",
                 "+ is_complete() : Boolean"])
    room = Box("Room", 790, 640, 300,
               ["- number : String {unique / hôtel}", "- category : CategorieChambre",
                "- capacity : Integer [1..6]", "- price_per_night : Decimal", "- status : StatutChambre",
                "- description : Text"], ["+ is_free_between(arrivée, départ) : Boolean"])
    bracelet = Box("Bracelet", 790, 880, 210, ["- design : Image (IA)", "- code_acces : String",
                                               "- date_generation : DateTime"], stereo="à venir", kind="planned")
    clean = Box("CleaningTask", 790, 1080, 300, ["- scheduled_for : DateTime", "- status : {PENDING, DONE}",
                                                 "- done_at : DateTime [0..1]", "- note : String",
                                                 "- reminded : Boolean"])

    serv = Box("HotelService", 1210, 80, 270, ["- name : String", "- price : Decimal",
                                               "- billing : {STAY, NIGHT, PERSON}"])
    plan = Box("BookingPlan", 1210, 190, 270, ["- name : String", "- board : Formule", "- description : String",
                                               "- supplement : Decimal"])
    img = Box("HotelImage", 1210, 320, 270, ["- image : Image", "- created_at : DateTime"])
    amen = Box("HotelAmenity", 1210, 420, 270, ["- kind : {POOL, BEACH, SPA, WIFI, …}", "- quantity : Integer",
                                                "- is_free : Boolean", "- detail : String"], ["+ text() : String"])
    rtype = Box("RoomType", 1210, 580, 270, ["- category : CategorieChambre", "- capacity : Integer [1..6]",
                                             "- size_m2 : Integer", "- bed : String", "- view : String",
                                             "- features : List<String>", "- description : Text"])
    equip = Box("Equipement", 1210, 770, 270, ["- nom : String", "- quantite : Integer", "- seuil : Integer"],
                ["+ est_bas() : Boolean"], stereo="à venir", kind="planned")
    prev = Box("PrevisionOccupation", 1210, 930, 270, ["- date : Date", "- taux_prevu : Decimal",
                                                       "- chambres_libres : Integer", "- modele : String"],
               stereo="à venir", kind="planned")

    event = Box("Event", 1600, 80, 260, ["- title : String", "- category : {SOIREE, CONCERT, GALA, …}",
                                         "- image : Image", "- description : Text", "- start : DateTime",
                                         "- end : DateTime [0..1]", "- location : String", "- capacity : Integer",
                                         "- price : Decimal"])
    menu = Box("Menu", 1600, 330, 260, ["- date : Date", "- name : String", "- category : {ENTREE, PLAT,",
                                        "      DESSERT, BOISSON}", "- description : Text", "- price : Decimal",
                                        "- image : Image"])
    stock = Box("StockProduct", 1600, 560, 260, ["- name : String", "- category : {LEGUMES, VIANDE, …}",
                                                 "- quantity : Decimal", "- unit : {KG, L, PIECE}",
                                                 "- threshold : Decimal", "- image : Image",
                                                 "- updated_at : DateTime"], ["+ is_low() : Boolean"])
    st_res = Box("StatutReservation", 1950, 80, 270, ["PENDING (réclamée)", "CONFIRMED", "CHECKED_IN", "CHECKED_OUT",
                                                      "CANCELLED", "REFUSED", "NO_SHOW (client absent)"],
                 stereo="enumeration", kind="enum")
    st_room = Box("StatutChambre", 1950, 300, 270, ["AVAILABLE", "OCCUPIED", "TO_CLEAN", "MAINTENANCE"],
                  stereo="enumeration", kind="enum")
    cat_room = Box("CategorieChambre", 1950, 470, 270, ["NORMAL", "VIP", "COUPLE", "FAMILY"],
                   stereo="enumeration", kind="enum")
    role = Box("Role", 1950, 640, 270, ["CLIENT", "ADMIN", "RH", "RECEPTIONIST", "CLEANER", "CHEF"],
               stereo="enumeration", kind="enum")
    tcontrat = Box("TypeContrat", 1950, 840, 270, ["CDI", "CDD", "SAISON", "STAGE"], stereo="enumeration",
                   kind="enum")
    formule = Box("Formule", 1950, 1010, 270, ["ROOM_ONLY", "BREAKFAST", "HALF_BOARD", "FULL_BOARD",
                                               "ALL_INCLUSIVE"], stereo="enumeration", kind="enum")
    boxes = [notif, user, avis, contrat, payslip, leave, promo, booking, reserv, invoice, paiement, hotel, room,
             bracelet, clean, serv, plan, img, amen, rtype, equip, prev, event, menu, stock, st_res, st_room,
             cat_room, role, tcontrat, formule]

    # ---------------- associations implémentées ----------------
    c.rel([(165, user.y), (165, notif.b)], "1", "0..*", "reçoit", comp=True, lab=(195, 212))
    c.rel([(user.r, 285), (hotel.x, 285)], "1", "0..*", "possède (admin)", lab=(560, 278))
    c.rel([(hotel.x, 345), (user.r, 345)], "0..1", "0..*", "travaille à (personnel)", lab=(560, 368))
    c.rel([(user.r, 430), (booking.x, 430)], "1", "0..*", "demande (client)", lab=(375, 420), mb_off=(0, -26))
    c.rel([(840, hotel.b), (840, 470), (booking.r, 470)], "1", "0..*")
    c.rel([(booking.cx, booking.b), (booking.cx, reserv.y)], "0..1", "1..*", comp=True)
    c.rel([(300, user.b), (reserv.x, 745)], "1", "0..*", "réserve (client)", lab=(360, 640))
    c.rel([(hotel.cx + 60, hotel.b), (hotel.cx + 60, room.y)], "0..1", "0..*", comp=True)
    c.rel([(room.x, 760), (reserv.r, 760)], "1", "0..*", "concerne")
    c.rel([(invoice.cx, reserv.b), (invoice.cx, invoice.y)], "1", "0..1", comp=True)
    c.rel([(room.r - 40, room.b), (room.r - 40, clean.y)], "1", "0..*", comp=True)
    c.rel([(310, user.b), (310, 1440), (930, 1440), (930, clean.b)], "0..1", "0..*", "assignée à (agent de nettoyage)",
          lab=(620, 1433))
    for part in (serv, plan, img):
        c.rel([(hotel.r, part.y + 38), (part.x, part.y + 38)], "1", "0..*", comp=True)
    # équipements et fiches des types de chambre : tronc sous l'hôtel
    c.rel([(hotel.r, 405), (1150, 405), (1150, amen.y + 38), (amen.x, amen.y + 38)], "1", "0..*", comp=True)
    c.rel([(1150, amen.y + 38), (1150, rtype.y + 38), (rtype.x, rtype.y + 38)], "", "0..4")
    # ressources humaines : tronc à gauche de User
    c.rel([(user.x, 440), (18, 440), (18, 1495), (contrat.cx, 1495), (contrat.cx, contrat.y)], "1", "0..1",
          comp=True, lab=(110, 1488), label="emploie")
    c.rel([(contrat.cx, 1495), (payslip.cx, 1495), (payslip.cx, payslip.y)], "", "0..*")
    c.rel([(payslip.cx, 1495), (leave.cx, 1495), (leave.cx, leave.y)], "", "0..*")

    # ---------------- associations à venir ----------------
    c.rel([(260, user.b), (260, avis.y)], "1", "0..*", "rédige", planned=True, lab=(232, 700))
    c.rel([(reserv.x, 830), (avis.r, 830)], "1", "0..1", planned=True)
    c.rel([(hotel.x, 150), (promo.r, 150)], "1", "0..*", "propose", planned=True)
    c.rel([(promo.cx, promo.b), (promo.cx, booking.y)], "0..1", "0..*", "appliquée à", planned=True, lab=(600, 250))
    c.rel([(invoice.cx, invoice.b), (invoice.cx, paiement.y)], "1", "0..*", planned=True)
    c.rel([(reserv.r, 860), (bracelet.x, 905)], "1", "0..1", planned=True)
    c.rel([(1130, 420), (1130, equip.y + 40), (equip.x, equip.y + 40)], "1", "0..*", planned=True)
    c.rel([(1110, 420), (1110, prev.y + 40), (prev.x, prev.y + 40)], "1", "0..*", planned=True)

    for bx in boxes:
        bx.draw(c.boxes)

    # Event, Menu et StockProduct appartiennent à un hôtel (BUG-15 corrigé) : tronc commun au-dessus des boîtes
    trunk_x = 1560
    c.rel([(hotel.r - 30, hotel.y), (hotel.r - 30, 62), (trunk_x, 62), (trunk_x, event.y + 40), (event.x, event.y + 40)],
          "1", "0..*")
    for part in (menu, stock):
        c.rel([(trunk_x, event.y + 40), (trunk_x, part.y + 40), (part.x, part.y + 40)], "", "0..*")
    ly = 1560
    c.top.append(f'<polygon points="1600,{ly} 1610,{ly-6} 1620,{ly} 1610,{ly+6}" fill="{INK}"/>')
    c.top.append(f'<line x1="1620" y1="{ly}" x2="1660" y2="{ly}" stroke="{INK}" stroke-width="1.4"/>')
    c.top.append(t(1670, ly + 5, "composition : la partie n'existe pas sans le tout", 13, anchor="start"))
    c.top.append(f'<rect x="1600" y="{ly+20}" width="34" height="20" fill="{FILL}" stroke="{RED}" stroke-width="1.5"/>')
    c.top.append(t(1644, ly + 35, "classe implémentée (modèle Django)", 13, anchor="start"))
    c.top.append(f'<rect x="1600" y="{ly+50}" width="34" height="20" fill="{PLAN_FILL}" stroke="{PLAN_INK}" '
                 'stroke-width="1.5" stroke-dasharray="7 4"/>')
    c.top.append(t(1644, ly + 65, "classe à venir (sprints 6 à 9)", 13, anchor="start", style="italic", fill=PLAN_INK))
    return svg(W, H, [c.lines, c.boxes, c.top], "Diagramme de classes")


(OUT / "diagramme_cas_utilisation_global.svg").write_text(use_case_diagram(), encoding="utf-8")
(OUT / "diagramme_de_classes.svg").write_text(class_diagram(), encoding="utf-8")
print("ok")
