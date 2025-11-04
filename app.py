# app.py
# Assistant Revente Vinted — Accès 30 jours par email + admin
# Copie-colle ce fichier dans ton repo GitHub puis déploie sur Streamlit Cloud.

import streamlit as st
import pandas as pd
import os
from datetime import datetime, timedelta
import smtplib
from email.message import EmailMessage
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote_plus, urljoin
import time

# ---------------- CONFIG ----------------
APP_TITLE = "Assistant Revente Vinted"
PRICE_TEXT = "25,99 €/mois"
# Ton code admin/maître (change-le). Toi seul doit le connaître.
ADMIN_MASTER_CODE = "azertylolo123@"  

# Fichier local pour stocker abonnés (sera créé si n'existe pas)
SUBSCRIBERS_FILE = "subscribers.csv"

# SMTP / Email — optionnel, à configurer via Streamlit Secrets pour envoi réel
# Dans Streamlit Cloud: Manage app -> Secrets -> ajoute SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL
USE_SMTP = all(k in st.secrets for k in ("SMTP_SERVER", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "FROM_EMAIL"))

# ---------------- UTILITAIRES ABBONÉS ----------------
def load_subscribers():
    if os.path.exists(SUBSCRIBERS_FILE):
        try:
            df = pd.read_csv(SUBSCRIBERS_FILE, parse_dates=["start_date", "expiry_date"])
            return df
        except Exception:
            return pd.DataFrame(columns=["email","start_date","expiry_date"])
    else:
        return pd.DataFrame(columns=["email","start_date","expiry_date"])

def save_subscribers(df):
    df.to_csv(SUBSCRIBERS_FILE, index=False)

def add_subscriber(email, days_valid=30):
    df = load_subscribers()
    now = datetime.utcnow()
    expiry = now + timedelta(days=days_valid)
    # si existe déjà, met à jour la date d'expiration
    if email in df['email'].values:
        df.loc[df['email'] == email, 'start_date'] = now
        df.loc[df['email'] == email, 'expiry_date'] = expiry
    else:
        df = pd.concat([df, pd.DataFrame([{"email": email, "start_date": now, "expiry_date": expiry}])], ignore_index=True)
    save_subscribers(df)
    return True

def remove_subscriber(email):
    df = load_subscribers()
    df = df[df['email'] != email]
    save_subscribers(df)

def check_access(email):
    df = load_subscribers()
    row = df[df['email'] == email]
    if row.empty:
        return False, None
    expiry = pd.to_datetime(row.iloc[0]['expiry_date'])
    now = datetime.utcnow()
    days_left = (expiry - now).days
    valid = expiry >= now
    return valid, days_left

def subscribers_expiring_in(days):
    df = load_subscribers()
    now = datetime.utcnow()
    target = now + timedelta(days=days)
    if df.empty:
        return pd.DataFrame(columns=df.columns)
    df['expiry_date'] = pd.to_datetime(df['expiry_date'])
    return df[(df['expiry_date'] >= target.replace(hour=0, minute=0, second=0, microsecond=0)) &
              (df['expiry_date'] < (target + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0))]

# ---------------- EMAIL SENDER (optionnel) ----------------
def send_email(to_email, subject, body):
    """Envoie un e-mail si SMTP configuré dans st.secrets, sinon renvoie False."""
    if not USE_SMTP:
        return False, "SMTP non configuré (utilise st.secrets pour SMTP_SERVER etc.)"
    try:
        server = st.secrets["SMTP_SERVER"]
        port = int(st.secrets["SMTP_PORT"])
        user = st.secrets["SMTP_USER"]
        password = st.secrets["SMTP_PASSWORD"]
        from_email = st.secrets["FROM_EMAIL"]

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_email
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(server, port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)
        return True, "Envoyé"
    except Exception as e:
        return False, str(e)

# ---------------- VINTED SCRAPER (simple) ----------------
def search_vinted(query, max_pages=2, pause=1.0):
    results = []
    headers = {"User-Agent": "Mozilla/5.0"}
    encoded = quote_plus(query)
    for page in range(1, max_pages+1):
        url = f"https://www.vinted.fr/catalog?search_text={encoded}&page={page}"
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code != 200:
                continue
        except Exception:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        items = soup.select(".feed-grid__item") or soup.select(".catalog-item") or []
        for it in items:
            title_tag = it.select_one(".feed-grid__item-title") or it.select_one("h3")
            price_tag = it.select_one(".feed-grid__item-price") or it.select_one(".price")
            link_tag = it.find('a', href=True)
            if not (title_tag and price_tag and link_tag):
                continue
            price_text = price_tag.get_text().replace("€","").replace(",",".").strip()
            cleaned = ''.join(ch for ch in price_text if (ch.isdigit() or ch=='.'))
            try:
                price = float(cleaned)
            except:
                continue
            title = title_tag.get_text().strip()
            link = urljoin("https://www.vinted.fr", link_tag['href'])
            results.append({"title": title, "price": price, "link": link})
        time.sleep(pause)
    return results

# ---------------- UI ----------------
st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(APP_TITLE)

st.markdown(f"**Accès par abonnement : {PRICE_TEXT}** — l'accès est lié à l'adresse e-mail et est valable 30 jours après paiement.")

# Choix entre "connexion client" ou "admin"
mode = st.radio("Vous êtes :", ("Client / Utilisateur", "Administrateur (moi)"))

if mode == "Client / Utilisateur":
    st.subheader("Connexion client")
    email = st.text_input("Entrez votre adresse e-mail (celle utilisée pour le paiement) :")
    if st.button("Vérifier l'accès"):
        if not email:
            st.error("Entrez une adresse e-mail.")
        else:
            ok, days_left = check_access(email)
            if ok:
                st.success(f"Accès actif — il reste environ {days_left} jour(s).")
                # Afficher l'app principale
                st.markdown("---")
                st.header("🔍 Analyse Vinted")
                query = st.text_input("Marque ou catégorie (ex: 'nike', 'veste en cuir')", key="query_client")
                max_pages = st.slider("Pages à scrapper", 1, 5, 2)
                pause = st.slider("Pause entre pages (s)", 0.5, 5.0, 1.0, step=0.5)
                photo = st.file_uploader("Photo (optionnel)", type=['png','jpg','jpeg'])
                multiplier = st.selectbox("Multiplier profit", [2,2.5,3], index=0)
                if st.button("Lancer la recherche", key="search_client"):
                    if not query:
                        st.error("Entrez une question.")
                    else:
                        with st.spinner("Recherche..."):
                            items = search_vinted(query, max_pages=max_pages, pause=pause)
                        if not items:
                            st.warning("Aucun résultat trouvé.")
                        else:
                            df = pd.DataFrame(items)
                            df[f'Profit x{int(multiplier)}'] = df['price'].apply(lambda x: round(x*(multiplier-1),2))
                            st.dataframe(df)
                            csv = df.to_csv(index=False).encode("utf-8")
                            st.download_button("Télécharger CSV", data=csv, file_name="vinted_products.csv")
                            if photo:
                                st.subheader("Description automatique")
                                st.write(f"Belle pièce ({photo.name}) en bon état.")
            else:
                st.error("Aucun abonnement actif trouvé pour cette adresse. Payez puis contactez l'admin pour recevoir l'accès.")

elif mode == "Administrateur (moi)":
    st.subheader("Zone admin — protection par code maître")
    admin_code = st.text_input("Entrez le code admin :", type="password")
    if admin_code != ADMIN_MASTER_CODE:
        st.warning("Code admin incorrect.")
        st.stop()

    st.success("Code admin validé — vous êtes connecté en mode administrateur.")
    st.markdown("### Gérer les abonnés")
    df = load_subscribers()
    st.write("Abonnés actuels :")
    if df.empty:
        st.info("Pas d'abonnés pour le moment.")
    else:
        # afficher tableau
        st.dataframe(df.assign(start_date=df['start_date'].astype(str), expiry_date=df['expiry_date'].astype(str)))

    st.markdown("#### Ajouter un abonné (après paiement)")
    new_email = st.text_input("Adresse e-mail du client à ajouter :")
    add_days = st.number_input("Durée en jours (par défaut 30)", min_value=1, max_value=365, value=30)
    if st.button("Ajouter / Renouveler l'abonnement"):
        if not new_email:
            st.error("Entre une adresse e-mail.")
        else:
            add_subscriber(new_email, days_valid=add_days)
            st.success(f"Abonné {new_email} ajouté / renouvelé pour {add_days} jours.")
            df = load_subscribers()
            st.experimental_rerun()

    st.markdown("#### Supprimer un abonné")
    rem_email = st.text_input("Adresse e-mail à supprimer :","", key="rem")
    if st.button("Supprimer l'abonné"):
        if not rem_email:
            st.error("Entre une adresse.")
        else:
            remove_subscriber(rem_email)
            st.success(f"{rem_email} supprimé.")
            st.experimental_rerun()

    st.markdown("#### Envoyer les rappels (1 jour avant expiration)")
    # Préparer liste
    exp_df = subscribers_expiring_in(1)
    if exp_df.empty:
        st.info("Aucun abonné n'expire demain.")
    else:
        st.write("Abonnés expirant demain :")
        st.dataframe(exp_df)
        if st.button("Envoyer les e-mails de rappel maintenant"):
            # envoi
            errors = []
            for _, row in exp_df.iterrows():
                to = row['email']
                subj = "Rappel — votre abonnement expire demain"
                body = (f"Bonjour,\n\nVotre abonnement pour {APP_TITLE} expire demain ({row['expiry_date']}). "
                        "Si vous souhaitez renouveler, merci de payer 25,99 € puis nous vous renverrons un accès.\n\nCordialement.")
                sent, info = send_email(to, subj, body)
                if not sent:
                    errors.append((to, info))
            if not errors:
                st.success("Rappels envoyés (ou prévisualisés si SMTP non configuré).")
            else:
                st.warning("Certains e-mails n'ont pas pu être envoyés. Voir détails ci-dessous.")
                st.write(errors)

    st.markdown("#### Actions manuelles / export")
    if st.button("Exporter la liste d'abonnés (.csv)"):
        df = load_subscribers()
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Télécharger CSV abonnées", data=csv, file_name="subscribers_export.csv")

st.markdown("---")
st.caption("Remarque : pour envoyer les e-mails automatiquement, configure SMTP dans les secrets de l'app (SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL).")
