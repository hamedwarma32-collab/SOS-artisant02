(function () {
  let evenementInstallation = null;

  function activerRevelations() {
    const mouvementReduit = window.matchMedia
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (mouvementReduit || !("IntersectionObserver" in window)) return;

    const elements = document.querySelectorAll(
      "main > h1, main > p, main > #bouton, .localisation-client, "
      + ".resultats-recherche, .demande-artisan, .page-interne, "
      + ".page-specialite, .inscription-page, .assistant-ia"
    );
    if (elements.length === 0) return;

    const observateur = new IntersectionObserver(function (entrees, observer) {
      entrees.forEach(function (entree) {
        if (!entree.isIntersecting) return;
        entree.target.classList.add("scroll-reveal-visible");
        observer.unobserve(entree.target);
      });
    }, {
      threshold: 0.12,
      rootMargin: "0px 0px -24px 0px"
    });

    elements.forEach(function (element) {
      element.classList.add("scroll-reveal");
      observateur.observe(element);
    });
  }

  async function masquerLiensConnexionSiConnecte() {
    const liensConnexion = document.querySelectorAll('a[href$="connexion.html"]');
    if (liensConnexion.length === 0) return;

    try {
      const response = await fetch("/api/me", { credentials: "same-origin" });
      if (response.status === 401) return;
      if (!response.ok) throw new Error("Impossible de vérifier la session du compte.");

      const data = await response.json();
      if (!data.user) throw new Error("La réponse du serveur ne contient aucun compte.");
      liensConnexion.forEach(function (lien) {
        lien.hidden = true;
      });
    } catch (erreur) {
      console.error("Impossible d'actualiser les liens de connexion.", erreur);
    }
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("../sw.js").catch(function (erreur) {
        console.error("Impossible d'activer le mode hors connexion.", erreur);
      });
    });
  }

  window.addEventListener("beforeinstallprompt", function (event) {
    event.preventDefault();
    evenementInstallation = event;

    const bouton = document.getElementById("boutonInstallerApplication");
    if (bouton) bouton.hidden = false;
  });

  window.addEventListener("DOMContentLoaded", function () {
    activerRevelations();
    masquerLiensConnexionSiConnecte();

    const bouton = document.getElementById("boutonInstallerApplication");
    if (!bouton) return;

    bouton.addEventListener("click", async function () {
      if (!evenementInstallation) {
        bouton.textContent = "Utilisez le menu du navigateur pour installer";
        return;
      }

      evenementInstallation.prompt();
      await evenementInstallation.userChoice;
      evenementInstallation = null;
      bouton.hidden = true;
    });
  });

  window.addEventListener("appinstalled", function () {
    const bouton = document.getElementById("boutonInstallerApplication");
    if (bouton) bouton.hidden = true;
  });
})();
