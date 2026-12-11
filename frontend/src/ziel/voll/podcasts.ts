// Bauziel volle App (RAD-17): Podcasts und Werbestellen über das eigene Backend.
import { api } from "../../lib/api.js";
import { BackendPodcastquelle } from "../../lib/podcasts/backend";
import { BackendAusschnitt } from "../../lib/podcasts/ausschnitt/backend";
import type { Ausschnittquelle } from "../../lib/podcasts/ausschnitt/quelle";
import { BackendWerbequelle, type Werbequelle } from "../../lib/podcasts/werbung";
import type { Podcastquelle, Teilempfang } from "../../lib/podcasts/quelle";

export const podcastquelle: Podcastquelle = new BackendPodcastquelle(api);
export const werbequelle: Werbequelle = new BackendWerbequelle(api.baseUrl);
/** Ausschnitt als Audiodatei (RAD-172): der Pi schneidet jede Folge */
export const ausschnittquelle: Ausschnittquelle = new BackendAusschnitt(api.baseUrl);
/** geteilte Links führen auf die Basic (RAD-171); die volle App empfängt keine */
export const teilempfang: Teilempfang | null = null;
