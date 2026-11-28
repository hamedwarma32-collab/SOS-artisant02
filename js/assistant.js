(function () {
    const formulaire = document.getElementById("formulaireAssistant");
    const champMessage = document.getElementById("messageAssistant");
    const consentement = document.getElementById("consentementAssistant");
    const conversationElement = document.getElementById("conversationAssistant");
    const artisansElement = document.getElementById("artisansAssistant");
    const statut = document.getElementById("statutAssistant");
    const boutonPreparer = document.getElementById("preparerDemandeAssistant");
    const historique = [];
    let brouillon = null;

    function afficherConversation() {
        conversationElement.replaceChildren();
        historique.forEach(function (message) {
            const element = document.createElement("p");
            element.className = message.role === "user" ? "message-utilisateur" : "message-assistant";
            element.textContent = message.content;
            conversationElement.appendChild(element);
        });
    }

    function afficherArtisans(artisans, rechercheEffectuee) {
        artisansElement.replaceChildren();
        if (!rechercheEffectuee) return;
        if (!Array.isArray(artisans)) return;
        if (artisans.length === 0) {
            const vide = document.createElement("p");
            vide.textContent = "Aucun artisan correspondant n’a été trouvé dans l’annuaire.";
            artisansElement.appendChild(vide);
            return;
        }

        const titre = document.createElement("h3");
        titre.textContent = "Artisans correspondants";
        artisansElement.appendChild(titre);

        artisans.forEach(function (artisan) {
            const carte = document.createElement("article");
            carte.className = "artisan-carte";
            const nom = document.createElement("h4");
            nom.textContent = [artisan.prenom, artisan.nom].filter(Boolean).join(" ");
            const metier = document.createElement("p");
            metier.textContent = "Métier : " + (artisan.specialite || "Non indiqué");
            const lieu = document.createElement("p");
            lieu.textContent = [artisan.quartier, artisan.ville].filter(Boolean).join(", ");
            carte.append(nom, metier, lieu);

            if (typeof artisan.telephone === "string" && artisan.telephone) {
                const telephone = artisan.telephone.replace(/[^\d+]/g, "");
                const appel = document.createElement("a");
                appel.href = "tel:" + telephone;
                appel.textContent = "Appeler : " + artisan.telephone;
                carte.appendChild(appel);
            }
            artisansElement.appendChild(carte);
        });
    }

    formulaire.addEventListener("submit", async function (event) {
        event.preventDefault();
        const contenu = champMessage.value.trim();
        if (!contenu || !consentement.checked) return;

        const prochainHistorique = historique.concat([{ role: "user", content: contenu }]).slice(-8);
        statut.textContent = "L’assistant réfléchit…";
        formulaire.querySelector("button[type='submit']").disabled = true;
        boutonPreparer.hidden = true;
        artisansElement.replaceChildren();

        try {
            const resultat = await window.sosApi.request("/api/assistant", {
                method: "POST",
                body: {
                    messages: prochainHistorique,
                    consent: consentement.checked
                }
            });
            historique.splice(0, historique.length, ...prochainHistorique, {
                role: "assistant",
                content: resultat.reply
            });
            while (historique.length > 8) historique.shift();
            afficherConversation();
            afficherArtisans(resultat.artisans, resultat.searched);
            brouillon = resultat.draft;
            boutonPreparer.hidden = !brouillon;
            champMessage.value = "";
            statut.textContent = "";
        } catch (erreur) {
            statut.textContent = erreur.message || "Impossible de joindre l’assistant IA.";
        } finally {
            formulaire.querySelector("button[type='submit']").disabled = false;
        }
    });

    boutonPreparer.addEventListener("click", function () {
        if (!brouillon) return;
        const formulaireDemande = document.getElementById("formulaireArtisan");
        formulaireDemande.elements.probleme.value = brouillon.probleme || "";
        formulaireDemande.elements.specialite.value = brouillon.specialite || "automatique";
        formulaireDemande.elements.ville.value = brouillon.ville || "";
        formulaireDemande.elements.quartier.value = brouillon.quartier || "";
        formulaireDemande.scrollIntoView({ behavior: "smooth", block: "center" });
        document.getElementById("messageDemande").textContent =
            "Vérifie les informations préremplies avant d’envoyer ta demande.";
    });
})();
