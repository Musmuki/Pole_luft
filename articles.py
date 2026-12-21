"""Explainer pages (hand-written, sources checked 2026-12-21). Each: slug -> (title, description, body HTML)."""

LUFTIONEN = """<nav><a href="{base}/">Alle Städte</a></nav>
<h1>Luftionen: Was ist dran an der „Ionen-Wirkung“?</h1>
<p class="sub">Erklärseite zum Biowetter. Stand der Quellen: Dezember 2026.</p>

<section><h2>Kurz gesagt</h2>
<ul>
<li>Dass negative Luftionen allgemein die Stimmung heben oder positive Ionen Kopfschmerzen machen, ist <strong>nicht belegt</strong>.</li>
<li>Bei <strong>Winterdepression</strong> gibt es Hinweise, dass sehr hohe Mengen negativer Ionen aus Spezialgeräten helfen können – aus wenigen, kleinen Studien.</li>
<li>Viele Ionisatoren für zu Hause erzeugen nebenbei <strong>Ozon</strong>, ein Reizgas. Das Umweltbundesamt rät davon ab.</li>
</ul></section>

<section><h2>Was sind Luftionen?</h2>
<p>Luft enthält immer ein paar elektrisch geladene Teilchen. Sie entstehen zum Beispiel durch natürliche Radioaktivität im Boden, durch kosmische Strahlung, an Wasserfällen und in der Brandung, wo Wassertropfen zerstäuben, und bei Gewittern. Man unterscheidet negativ und positiv geladene Ionen. In Innenräumen, in Autos und in Stadtluft sind es meist weniger als an der Küste oder im Gebirge.</p></section>

<section><h2>Woher die Idee kommt</h2>
<p>In den 1970er-Jahren untersuchte eine Forschungsgruppe um Felix Sulman in Israel wetterfühlige Menschen bei heißen, trockenen Wüstenwinden (Scharav). Sie maß dabei mehr Luftionen mit leichtem Übergewicht positiver Ionen und vermutete, dass dies bei einem Teil der Menschen Serotonin freisetzt und Schlafstörungen, Anspannung, Migräne und Herzklopfen auslöst – ein „Serotonin-Reizsyndrom“
(<a href="https://pubmed.ncbi.nlm.nih.gov/4443124/">Sulman u. a., 1974</a>).</p>
<p>Populär wurde die Idee durch Sachbücher wie <em>The Ion Effect</em> von Fred Soyka und Alan Edmonds (1977, auf Spanisch „El efecto de los iones“). Sie übertrugen die Befunde auf Föhn, Klimaanlagen und Großstadtluft und empfahlen Ionengeneratoren für zu Hause.</p>
<p>Unabhängig bestätigt wurde das Serotonin-Reizsyndrom nicht. Insgesamt sind über die Jahrzehnte Hunderte Studien zu Luftionen erschienen: Manche berichten schwache Wirkungen, viele andere finden keine.</p></section>

<section><h2>Was die Forschung heute sagt</h2>
<p>Die gründlichste Zusammenfassung wertete 33 Studien aus den Jahren 1957 bis 2012 aus
(<a href="https://bmcpsychiatry.biomedcentral.com/articles/10.1186/1471-244X-13-29">Perez, Alexander und Bailey, BMC Psychiatry 2013</a>):</p>
<ul>
<li><strong>Stimmung, Angst, Entspannung, Schlaf, Wohlbefinden:</strong> kein einheitlicher Effekt – weder von negativen noch von positiven Ionen.</li>
<li><strong>Depression:</strong> In fünf Studien gingen negative Ionen mit niedrigeren Depressionswerten einher, am deutlichsten bei sehr hohen Mengen. Die Autoren betonen, dass der biologische Mechanismus ungeklärt ist.</li>
</ul>
<p>Die bekanntesten Studien dazu stammen von Michael Terman (Columbia University, New York) zur Winterdepression. Dort half eine Behandlung mit sehr vielen negativen Ionen besser als eine Scheinbehandlung mit wenigen Ionen, ähnlich gut wie Lichttherapie
(<a href="https://pubmed.ncbi.nlm.nih.gov/9783557/">Terman u. a., 1998</a>;
<a href="https://ajp.psychiatryonline.org/doi/abs/10.1176/ajp.2006.163.12.2126">Terman und Terman, 2006</a>).
Diese Geräte erzeugen allerdings ein Vielfaches dessen, was man in der Natur misst, und unabhängige Wiederholungen sind selten.</p></section>

<section><h2>Und die Ionisatoren für zu Hause?</h2>
<p>Luftreiniger mit Ionisator oder „Plasma“ können je nach Bauart Ozon erzeugen. Ozon reizt die Atemwege und kann mit anderen Stoffen in der Raumluft unerwünschte Folgeprodukte bilden. Das Umweltbundesamt lehnt eine Behandlung der Raumluft mit Ozon grundsätzlich ab und betont, dass Luftreiniger das Lüften nicht ersetzen
(<a href="https://www.umweltbundesamt.de/themen/mobile-luftreiniger-nur-als-ergaenzung-lueften">Umweltbundesamt</a>).
Gerade für Menschen mit Allergie oder Asthma ist frische, pollenarme Luft durch gezieltes Lüften meist die bessere Wahl.</p></section>

<section><h2>Warum fühlt sich Meeresluft trotzdem so gut an?</h2>
<p>Das Gefühl ist echt – nur sind Ionen dafür nicht die belegte Erklärung. Am Meer, im Wald oder nach einem Gewitter kommen viele Dinge zusammen: weniger Feinstaub und Pollen nach dem Regen, kühlere Luft, Bewegung, Licht, Ruhe und Abstand vom Alltag. Was davon wie stark wirkt, lässt sich kaum trennen.</p></section>

<section><h2>Was heißt das für Wetterfühlige?</h2>
<p>Wer bei bestimmten Wetterlagen Kopfschmerzen, Kreislaufprobleme oder Gelenkbeschwerden bemerkt, kann das <a href="{base}/">Biowetter des Deutschen Wetterdienstes</a> auf den Stadtseiten nutzen, um sich darauf einzustellen. Es beruht auf Wetterlagen, nicht auf Ionenmessungen. Bei anhaltenden Beschwerden hilft ärztlicher Rat mehr als jedes Gerät.</p>
<p class="meta">Keine medizinische Beratung. Diese Seite fasst veröffentlichte Studien zusammen; sie ist nicht von einer Ärztin oder einem Arzt geprüft.</p></section>
"""

ARTICLES = {
    "luftionen": ("Luftionen: Was ist dran an der Ionen-Wirkung?",
                  "Machen negative Luftionen gute Laune und positive Ionen Kopfschmerzen? Was Studien seit den 1970er-Jahren zeigen – "
                  "vom Föhn bis zum Ionisator, mit Quellen.",
                  LUFTIONEN),
}
