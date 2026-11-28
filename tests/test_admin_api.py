import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

temporary_directory = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(temporary_directory.name) / "test.sqlite3")
os.environ["COOKIE_SECURE"] = "false"

import server
from werkzeug.security import generate_password_hash


class AdminApiTests(unittest.TestCase):
    def setUp(self):
        server.DATABASE_PATH = Path(temporary_directory.name) / (self.id().split(".")[-1] + ".sqlite3")
        if server.DATABASE_PATH.exists():
            server.DATABASE_PATH.unlink()
        server.initialize_database()
        server.app.config.update(TESTING=True)
        self.client = server.app.test_client()
        csrf = self.client.get("/api/csrf").get_json()
        self.csrf = csrf["csrfToken"]

    def csrf_headers(self):
        return {"X-CSRF-Token": self.csrf}

    def test_public_registration_cannot_create_an_admin(self):
        response = self.client.post(
            "/api/register",
            json={"typeCompte": "admin"},
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/admin/users").status_code, 401)

    def test_server_files_are_not_publicly_served(self):
        self.assertEqual(self.client.get("/server.py").status_code, 404)
        admin_page = self.client.get("/html/admin.html")
        self.assertEqual(admin_page.status_code, 200)
        admin_page.close()

    def test_home_redirects_to_the_html_entrypoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/html/index.html")
        index_page = self.client.get(response.headers["Location"])
        self.assertEqual(index_page.status_code, 200)
        index_page.close()

    def test_assistant_is_on_its_own_page_with_a_homepage_link(self):
        home_page = self.client.get("/html/index.html")
        self.assertIn(b'href="assistant.html"', home_page.data)
        self.assertNotIn(b'id="formulaireAssistant"', home_page.data)
        home_page.close()

        assistant_page = self.client.get("/html/assistant.html")
        self.assertEqual(assistant_page.status_code, 200)
        self.assertIn(b'id="formulaireAssistant"', assistant_page.data)
        self.assertIn(b'../js/assistant.js', assistant_page.data)
        assistant_page.close()

    def test_assistant_requires_an_openai_api_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            response = self.client.post(
                "/api/assistant",
                json={
                    "consent": True,
                    "messages": [{"role": "user", "content": "Mon robinet fuit."}],
                },
                headers=self.csrf_headers(),
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("pas encore configuré", response.get_json()["error"])

    def test_assistant_requires_consent_before_calling_openai(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            with patch("server.demander_reponse_assistant") as assistant_mock:
                response = self.client.post(
                    "/api/assistant",
                    json={"messages": [{"role": "user", "content": "Bonjour."}]},
                    headers=self.csrf_headers(),
                )
        self.assertEqual(response.status_code, 400)
        assistant_mock.assert_not_called()

    def test_assistant_limits_requests_per_ip(self):
        resultat_ia = {
            "reply": "Je peux vous aider.",
            "specialite": None,
            "ville": None,
            "quartier": None,
            "probleme": None,
            "search": False,
            "draft": False,
        }
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            with patch("server.demander_reponse_assistant", return_value=resultat_ia) as assistant_mock:
                for _ in range(10):
                    response = self.client.post(
                        "/api/assistant",
                        json={
                            "consent": True,
                            "messages": [{"role": "user", "content": "Bonjour."}],
                        },
                        headers=self.csrf_headers(),
                    )
                    self.assertEqual(response.status_code, 200)

                limited = self.client.post(
                    "/api/assistant",
                    json={
                        "consent": True,
                        "messages": [{"role": "user", "content": "Bonjour."}],
                    },
                    headers=self.csrf_headers(),
                )

        self.assertEqual(limited.status_code, 429)
        self.assertEqual(assistant_mock.call_count, 10)

    def test_assistant_searches_published_artisans_and_prepares_a_draft(self):
        with server.connect_database() as database:
            database.execute(
                """
                INSERT INTO users
                    (nom, prenom, telephone, email, role, ville, quartier,
                     specialite, publication_annuaire, mot_de_passe)
                VALUES (?, ?, ?, ?, 'artisan', ?, ?, ?, 1, ?)
                """,
                ("Koné", "Awa", "+2250700000010", "private@example.ci",
                 "Abidjan", "Cocody", "Plomberie",
                 generate_password_hash("test-password-long", method="scrypt")),
            )
            database.execute(
                """
                INSERT INTO users
                    (nom, prenom, telephone, email, role, ville, quartier,
                     specialite, publication_annuaire, mot_de_passe)
                VALUES (?, ?, ?, ?, 'artisan', ?, ?, ?, 0, ?)
                """,
                ("Non", "Publié", "+2250700000011", "hidden@example.ci",
                 "Abidjan", "Cocody", "Plomberie",
                 generate_password_hash("test-password-long", method="scrypt")),
            )

        resultat_ia = {
            "reply": "J'ai trouvé un plombier. La demande est prête à vérifier.",
            "specialite": "plomberie",
            "ville": "Abidjan",
            "quartier": "Cocody",
            "probleme": "Fuite de robinet",
            "search": True,
            "draft": True,
        }
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            with patch("server.demander_reponse_assistant", return_value=resultat_ia):
                response = self.client.post(
                    "/api/assistant",
                    json={
                        "consent": True,
                        "messages": [{"role": "user", "content": "Trouve un plombier à Cocody."}],
                    },
                    headers=self.csrf_headers(),
                )

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["searched"])
        self.assertEqual(len(data["artisans"]), 1)
        self.assertEqual(data["artisans"][0]["telephone"], "+2250700000010")
        self.assertNotIn("email", data["artisans"][0])
        self.assertEqual(data["draft"]["probleme"], "Fuite de robinet")

    def test_openai_request_masks_contact_details(self):
        provider_response = {
            "choices": [{
                "message": {
                    "content": json.dumps({"reply": "Je peux vous aider."})
                }
            }]
        }
        with patch(
            "server.urllib.request.urlopen",
            return_value=BytesIO(json.dumps(provider_response).encode("utf-8")),
        ) as openai_request:
            server.demander_reponse_assistant(
                [{
                    "role": "user",
                    "content": "Contactez-moi au +225 01 23 45 67 89, test@example.ci.",
                }],
                "test-secret",
            )

        outbound_request = openai_request.call_args.args[0]
        payload = json.loads(outbound_request.data.decode("utf-8"))
        contenu_envoye = payload["messages"][-1]["content"]
        self.assertNotIn("+225 01 23 45 67 89", contenu_envoye)
        self.assertNotIn("test@example.ci", contenu_envoye)
        self.assertEqual(outbound_request.get_header("Authorization"), "Bearer test-secret")

    def test_admin_can_manage_users_and_cannot_disable_self(self):
        with server.connect_database() as database:
            database.execute(
                """
                INSERT INTO users (nom, prenom, telephone, email, role, mot_de_passe)
                VALUES (?, ?, ?, ?, 'admin', ?)
                """,
                ("Admin", "Root", "+2250700000001", "admin@example.ci",
                 generate_password_hash("test-password-long", method="scrypt")),
            )
            database.execute(
                """
                INSERT INTO users (nom, prenom, telephone, email, role, mot_de_passe)
                VALUES (?, ?, ?, ?, 'client', ?)
                """,
                ("Client", "Test", "+2250700000002", "client@example.ci",
                 generate_password_hash("test-password-long", method="scrypt")),
            )

        login = self.client.post(
            "/api/login",
            json={"telephone": "+2250700000001", "motDePasse": "test-password-long"},
            headers=self.csrf_headers(),
        )
        self.assertEqual(login.status_code, 200)
        self.csrf = login.get_json()["csrfToken"]
        users = self.client.get("/api/admin/users")
        self.assertEqual(users.status_code, 200)
        client_user = next(user for user in users.get_json()["users"] if user["typeCompte"] == "client")

        disabled = self.client.patch(
            "/api/admin/users/" + str(client_user["id"]),
            json={"role": "client", "actif": False},
            headers=self.csrf_headers(),
        )
        self.assertEqual(disabled.status_code, 200)
        self_disable = self.client.patch(
            "/api/admin/users/" + str(next(
                user["id"] for user in users.get_json()["users"]
                if user["typeCompte"] == "admin"
            )),
            json={"role": "admin", "actif": False},
            headers=self.csrf_headers(),
        )
        self.assertEqual(self_disable.status_code, 400)


if __name__ == "__main__":
    unittest.main()
