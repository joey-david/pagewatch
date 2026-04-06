import unittest

from refresh_monitor import extract_posts_from_html


class ExtractPostsTests(unittest.TestCase):
    def test_ignores_sponsored_and_carousel_content(self):
        html = """
        <html>
          <body>
            <article>
              <a href="/ad/locations/1111111111">Studio meublé 18m²</a>
              <span>950 €</span>
              <span>Paris 75008 Saint-Augustin</span>
              <span>aujourd'hui à 09:12</span>
            </article>

            <article>
              <span>Sponsorisé</span>
              <a href="/ad/locations/2222222222">Annonce sponsorisée</a>
              <span>1 200 €</span>
            </article>

            <section>
              <div>Voir toutes ses annonces</div>
              <a href="/ad/locations/3333333333">Carrousel vendeur</a>
              <span>1 000 €</span>
              <span>Paris 75008</span>
            </section>
          </body>
        </html>
        """

        posts = extract_posts_from_html(html, "https://www.leboncoin.fr/recherche")
        self.assertEqual([post.post_id for post in posts], ["1111111111"])
        self.assertEqual(posts[0].title, "Studio meublé 18m²")

    def test_deduplicates_multiple_links_for_same_post(self):
        html = """
        <html>
          <body>
            <article>
              <a href="/ad/locations/4444444444">Appartement 22m²</a>
              <a href="/ad/locations/4444444444">Voir l'annonce</a>
              <span>1 050 €</span>
              <span>Paris 75008</span>
              <span>hier à 18:40</span>
            </article>
          </body>
        </html>
        """

        posts = extract_posts_from_html(html, "https://www.leboncoin.fr/recherche")
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].post_id, "4444444444")

    def test_ignores_promoted_a_la_une_entries_from_structured_data(self):
        html = """
        <html>
          <head>
            <script type="application/ld+json">
              {
                "@context": "https://schema.org",
                "itemListElement": [
                  {
                    "@type": "ListItem",
                    "url": "https://www.leboncoin.fr/ad/locations/5555555555",
                    "name": "À la une",
                    "offers": {"price": "1060", "priceCurrency": "EUR"}
                  },
                  {
                    "@type": "ListItem",
                    "url": "https://www.leboncoin.fr/ad/locations/6666666666",
                    "name": "Appartement, 1 pièce, 18 mètres carrés.",
                    "offers": {"price": "980", "priceCurrency": "EUR"}
                  }
                ]
              }
            </script>
          </head>
          <body></body>
        </html>
        """

        posts = extract_posts_from_html(html, "https://www.leboncoin.fr/recherche")
        self.assertEqual([post.post_id for post in posts], ["6666666666"])


if __name__ == "__main__":
    unittest.main()
