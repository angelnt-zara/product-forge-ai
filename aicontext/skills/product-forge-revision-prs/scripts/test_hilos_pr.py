"""Pruebas de extracción de PR enlazadas en los hilos de Teams."""

import unittest

from hilos_pr import prs_en_hilo


class PrsEnHiloTest(unittest.TestCase):
    def test_extracts_pull_request_from_structured_href_with_number_as_visible_text(self):
        hilo = {
            "texto_raiz": "Revisad la PR #50671",
            "respuestas": [],
            "prs": [
                {
                    "owner": "inditex",
                    "repo": "mic-productstorefront",
                    "numero": 50671,
                    "url": "https://github.com/inditex/mic-productstorefront/pull/50671",
                }
            ],
        }

        self.assertEqual(prs_en_hilo(hilo), [("mic-productstorefront", "50671")])

    def test_keeps_extracting_pull_request_from_plain_text(self):
        hilo = {
            "texto_raiz": "Revisad https://github.com/inditex/app-pacman/pull/1234",
            "respuestas": [],
        }

        self.assertEqual(prs_en_hilo(hilo), [("app-pacman", "1234")])

    def test_deduplicates_plain_text_and_structured_href(self):
        url = "https://github.com/inditex/mic-pacmanproducts/pull/5678"
        hilo = {
            "texto_raiz": f"{url} #5678",
            "respuestas": [],
            "prs": [{"url": url}],
        }

        self.assertEqual(prs_en_hilo(hilo), [("mic-pacmanproducts", "5678")])


if __name__ == "__main__":
    unittest.main()
