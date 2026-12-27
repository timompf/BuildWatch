// Erzeugt von app/daten.py, nicht von Hand ändern
export default {
 "format": 1,
 "karten": [
  {
   "key": "osm",
   "name": "OpenStreetMap",
   "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
   "quelle": "© OpenStreetMap-Mitwirkende",
   "zoom": 19,
   "wms": false,
   "laender": []
  },
  {
   "key": "dop-bw",
   "name": "Luftbild Baden-Württemberg",
   "url": "https://owsproxy.lgl-bw.de/owsproxy/ows/WMS_LGL-BW_ATKIS_DOP_20_C?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=IMAGES_DOP_20_RGB&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© LGL, www.lgl-bw.de, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-BW"
   ]
  },
  {
   "key": "dop-by",
   "name": "Luftbild Bayern",
   "url": "https://geoservices.bayern.de/od/wms/dop/v1/dop20?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=by_dop20c&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, CC BY 4.0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-BY"
   ]
  },
  {
   "key": "dop-bb",
   "name": "Luftbild Berlin und Brandenburg",
   "url": "https://isk.geobasis-bb.de/mapproxy/dop20c/service/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=bebb_dop20c&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE/LGB, Geoportal Berlin, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-BB",
    "DE-BE"
   ]
  },
  {
   "key": "dop-hb",
   "name": "Luftbild Bremen",
   "url": "https://geodienste.bremen.de/wms_dop10_2023?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=DOP10_2023_HB,DOP10_2023_BHV&STYLES=,&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "Landesamt GeoInformation Bremen, CC BY 4.0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-HB"
   ]
  },
  {
   "key": "dop-hh",
   "name": "Luftbild Hamburg",
   "url": "https://geodienste.hamburg.de/wms_dop_zeitreihe_unbelaubt?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=dop_zeitreihe_unbelaubt&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "Freie und Hansestadt Hamburg, LGV, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-HH"
   ]
  },
  {
   "key": "dop-he",
   "name": "Luftbild Hessen",
   "url": "https://www.gds-srv.hessen.de/cgi-bin/lika-services/ogc-free-images.ows?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=he_dop20_rgb&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© Hessische Verwaltung für Bodenmanagement und Geoinformation",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-HE"
   ]
  },
  {
   "key": "dop-mv",
   "name": "Luftbild Mecklenburg-Vorpommern",
   "url": "https://www.geodaten-mv.de/dienste/adv_dop?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=mv_dop&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE/M-V, CC BY 4.0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-MV"
   ]
  },
  {
   "key": "dop-ni",
   "name": "Luftbild Niedersachsen",
   "url": "https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=ni_dop20&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE/LGLN, CC BY 4.0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-NI"
   ]
  },
  {
   "key": "dop-nw",
   "name": "Luftbild Nordrhein-Westfalen",
   "url": "https://www.wms.nrw.de/geobasis/wms_nw_dop?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=nw_dop_rgb&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "Geobasis NRW, dl-de/zero-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-NW"
   ]
  },
  {
   "key": "dop-rp",
   "name": "Luftbild Rheinland-Pfalz",
   "url": "https://geo4.service24.rlp.de/wms/rp_dop20.fcgi?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=rp_dop20&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE / LVermGeoRP, dl-de/by-2-0, www.lvermgeo.rlp.de",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-RP"
   ]
  },
  {
   "key": "dop-sl",
   "name": "Luftbild Saarland",
   "url": "https://geoportal.saarland.de/freewms/truedop?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=sl_dop20_rgb&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis DE/LVGL-SL, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-SL"
   ]
  },
  {
   "key": "dop-sn",
   "name": "Luftbild Sachsen",
   "url": "https://geodienste.sachsen.de/wms_geosn_dop-rgb/guest?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=sn_dop_020&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoSN, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-SN"
   ]
  },
  {
   "key": "dop-st",
   "name": "Luftbild Sachsen-Anhalt",
   "url": "https://www.geodatenportal.sachsen-anhalt.de/wss/service/ST_LVermGeo_DOP_WMS_OpenData/guest?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=lsa_lvermgeo_dop20_2&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE/LVermGeo ST, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-ST"
   ]
  },
  {
   "key": "dop-sh",
   "name": "Luftbild Schleswig-Holstein",
   "url": "https://dienste.gdi-sh.de/WMS_SH_DOP20col_OpenGBD?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=sh_dop20_rgb&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GeoBasis-DE/LVermGeo SH, CC BY 4.0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-SH"
   ]
  },
  {
   "key": "dop-th",
   "name": "Luftbild Thüringen",
   "url": "https://www.geoproxy.geoportal-th.de/geoproxy/services/DOP?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=th_dop&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857&BBOX={bbox}&WIDTH={w}&HEIGHT={h}",
   "quelle": "© GDI-Th, dl-de/by-2-0",
   "zoom": 21,
   "wms": true,
   "laender": [
    "DE-TH"
   ]
  }
 ],
 "suche": "https://nominatim.openstreetmap.org/search",
 "umrisse": [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.private.coffee/api/interpreter"
 ],
 "stufen": {
  "iec": [
   {
    "name": "Überblicken",
    "px_m": 20,
    "farbe": "#6C7FD8",
    "hinweis": "Anwesenheit oder Bewegung feststellen"
   },
   {
    "name": "Umreißen",
    "px_m": 40,
    "farbe": "#2F7FD1",
    "hinweis": "Form und Bewegungsrichtung erkennen"
   },
   {
    "name": "Verfolgen",
    "px_m": 80,
    "farbe": "#16A394",
    "hinweis": "Personen, Fahrzeuge und Tiere unterscheiden"
   },
   {
    "name": "Wahrnehmen",
    "px_m": 125,
    "farbe": "#7DB83A",
    "hinweis": "Handlungen und Bewegungen nachvollziehen"
   },
   {
    "name": "Feststellen",
    "px_m": 250,
    "farbe": "#EFB118",
    "hinweis": "Personentyp oder Fahrzeugart bestimmen"
   },
   {
    "name": "Ermessen",
    "px_m": 500,
    "farbe": "#E8772E",
    "hinweis": "Bekannte Personen oder Kennzeichen bestätigen"
   },
   {
    "name": "Begutachten",
    "px_m": 1500,
    "farbe": "#C22B4B",
    "hinweis": "Identität mit höchster Detailtiefe beurteilen"
   }
  ],
  "en": [
   {
    "name": "Detektieren",
    "px_m": 25,
    "farbe": "#2F7FD1",
    "hinweis": "Person ist vorhanden"
   },
   {
    "name": "Beobachten",
    "px_m": 62.5,
    "farbe": "#16A394",
    "hinweis": "Kleidung und Verhalten erkennbar"
   },
   {
    "name": "Erkennen",
    "px_m": 125,
    "farbe": "#EFB118",
    "hinweis": "Bekannte Person wird wiedererkannt"
   },
   {
    "name": "Identifizieren",
    "px_m": 250,
    "farbe": "#D9402B",
    "hinweis": "Unbekannte Person ist identifizierbar"
   }
  ]
 },
 "geraete": {
  "cam_bullet": {
   "name": "Bullet-Kamera",
   "gruppe": "video",
   "bereich": true
  },
  "cam_dome": {
   "name": "Dome-Kamera",
   "gruppe": "video",
   "bereich": true
  },
  "cam_tele": {
   "name": "Kamera mit Teleobjektiv",
   "gruppe": "video",
   "bereich": true
  },
  "cam_ptz": {
   "name": "PTZ-Kamera",
   "gruppe": "video",
   "bereich": true
  },
  "cam_fisheye": {
   "name": "360°-Kamera (Fisheye)",
   "gruppe": "video",
   "bereich": true
  },
  "cam_pano": {
   "name": "180°-Panoramakamera",
   "gruppe": "video",
   "bereich": true
  },
  "cam_multi": {
   "name": "Mehrfachsensor-Kamera",
   "gruppe": "video",
   "bereich": true
  },
  "cam_door": {
   "name": "Türstation mit Kamera",
   "gruppe": "video",
   "bereich": true
  },
  "sign": {
   "name": "Hinweisschild",
   "gruppe": "video",
   "bereich": false
  },
  "nvr": {
   "name": "Rekorder (NVR)",
   "gruppe": "net",
   "bereich": false
  },
  "switch": {
   "name": "PoE-Switch",
   "gruppe": "net",
   "bereich": false
  },
  "ups": {
   "name": "USV",
   "gruppe": "net",
   "bereich": false
  },
  "rack": {
   "name": "Netzwerkschrank",
   "gruppe": "net",
   "bereich": false
  },
  "patch": {
   "name": "Patchfeld",
   "gruppe": "net",
   "bereich": false
  },
  "lamp": {
   "name": "Leuchte",
   "gruppe": "net",
   "bereich": true
  },
  "monitor": {
   "name": "Monitor",
   "gruppe": "net",
   "bereich": false
  },
  "ap": {
   "name": "WLAN-Zugangspunkt",
   "gruppe": "net",
   "bereich": false
  },
  "panel": {
   "name": "Einbruchmelderzentrale",
   "gruppe": "intrusion",
   "bereich": false
  },
  "pir": {
   "name": "Bewegungsmelder",
   "gruppe": "intrusion",
   "bereich": true
  },
  "curtain": {
   "name": "Vorhangmelder",
   "gruppe": "intrusion",
   "bereich": true
  },
  "pir_long": {
   "name": "Streckenmelder",
   "gruppe": "intrusion",
   "bereich": true
  },
  "dual": {
   "name": "Dual-Bewegungsmelder",
   "gruppe": "intrusion",
   "bereich": true
  },
  "ceiling": {
   "name": "Decken-Bewegungsmelder 360°",
   "gruppe": "intrusion",
   "bereich": true
  },
  "barrier": {
   "name": "Lichtschranke, Lichtvorhang",
   "gruppe": "intrusion",
   "bereich": false
  },
  "contact": {
   "name": "Magnetkontakt, Öffnung",
   "gruppe": "intrusion",
   "bereich": false
  },
  "bolt": {
   "name": "Riegelkontakt",
   "gruppe": "intrusion",
   "bereich": false
  },
  "shutter": {
   "name": "Rolltorkontakt",
   "gruppe": "intrusion",
   "bereich": false
  },
  "glassbreak": {
   "name": "Glasbruchmelder, akustisch",
   "gruppe": "intrusion",
   "bereich": true
  },
  "glass_sensor": {
   "name": "Glasbruchsensor, Scheibe",
   "gruppe": "intrusion",
   "bereich": false
  },
  "seismic": {
   "name": "Körperschallmelder",
   "gruppe": "intrusion",
   "bereich": false
  },
  "holdup": {
   "name": "Überfallmelder",
   "gruppe": "intrusion",
   "bereich": false
  },
  "mat": {
   "name": "Trittmatte",
   "gruppe": "intrusion",
   "bereich": false
  },
  "water": {
   "name": "Wassermelder",
   "gruppe": "intrusion",
   "bereich": false
  },
  "gas": {
   "name": "Gasmelder",
   "gruppe": "intrusion",
   "bereich": false
  },
  "co": {
   "name": "Kohlenmonoxidmelder",
   "gruppe": "intrusion",
   "bereich": false
  },
  "siren": {
   "name": "Sirene mit Blitz",
   "gruppe": "intrusion",
   "bereich": false
  },
  "siren_out": {
   "name": "Sirene ohne Blitz",
   "gruppe": "intrusion",
   "bereich": false
  },
  "siren_in": {
   "name": "Innensirene",
   "gruppe": "intrusion",
   "bereich": false
  },
  "keypad": {
   "name": "Bedienteil",
   "gruppe": "intrusion",
   "bereich": false
  },
  "arming": {
   "name": "Schalteinrichtung, Blockschloss",
   "gruppe": "intrusion",
   "bereich": false
  },
  "arm_reader": {
   "name": "Leser zum Scharfschalten",
   "gruppe": "intrusion",
   "bereich": false
  },
  "lock_element": {
   "name": "Sperrelement",
   "gruppe": "intrusion",
   "bereich": false
  },
  "intrusion_module": {
   "name": "Meldergruppen- und Busmodul",
   "gruppe": "intrusion",
   "bereich": false
  },
  "intrusion_psu": {
   "name": "Netzteil Einbruchmeldetechnik",
   "gruppe": "intrusion",
   "bereich": false
  },
  "dialer": {
   "name": "Übertragungseinrichtung Einbruch",
   "gruppe": "intrusion",
   "bereich": false
  },
  "fire_panel": {
   "name": "Brandmelderzentrale",
   "gruppe": "fire",
   "bereich": false
  },
  "smoke": {
   "name": "Rauchmelder, optisch",
   "gruppe": "fire",
   "bereich": false
  },
  "heat_max": {
   "name": "Wärmemelder, Maximal",
   "gruppe": "fire",
   "bereich": false
  },
  "heat_diff": {
   "name": "Wärmemelder, Differential",
   "gruppe": "fire",
   "bereich": false
  },
  "multi": {
   "name": "Mehrfachsensormelder",
   "gruppe": "fire",
   "bereich": false
  },
  "multi_co": {
   "name": "Mehrfachsensor mit CO",
   "gruppe": "fire",
   "bereich": false
  },
  "duct": {
   "name": "Lüftungskanalmelder",
   "gruppe": "fire",
   "bereich": false
  },
  "aspirating": {
   "name": "Ansaugrauchmelder",
   "gruppe": "fire",
   "bereich": false
  },
  "beam": {
   "name": "Linienförmiger Rauchmelder",
   "gruppe": "fire",
   "bereich": false
  },
  "line_heat": {
   "name": "Linienförmiger Wärmemelder",
   "gruppe": "fire",
   "bereich": false
  },
  "flame": {
   "name": "Flammenmelder",
   "gruppe": "fire",
   "bereich": false
  },
  "callpoint": {
   "name": "Handfeuermelder",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_sounder": {
   "name": "Signalgeber, akustisch",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_strobe": {
   "name": "Signalgeber, optisch",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_combi": {
   "name": "Signalgeber, Ton und Blitz",
   "gruppe": "fire",
   "bereich": false
  },
  "remote_led": {
   "name": "Melder-Parallelanzeige",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_module": {
   "name": "Ein-/Ausgabemodul (Koppler)",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_psu": {
   "name": "Netzteil Brandmeldetechnik",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_operator": {
   "name": "Abgesetztes Bedienfeld",
   "gruppe": "fire",
   "bereich": false
  },
  "fibs": {
   "name": "FIBS, Informations- und Bediensystem",
   "gruppe": "fire",
   "bereich": false
  },
  "fat": {
   "name": "FAT, Feuerwehr-Anzeigetableau",
   "gruppe": "fire",
   "bereich": false
  },
  "fbf": {
   "name": "FBF, Feuerwehr-Bedienfeld",
   "gruppe": "fire",
   "bereich": false
  },
  "fsd": {
   "name": "FSD, Feuerwehr-Schlüsseldepot",
   "gruppe": "fire",
   "bereich": false
  },
  "sda": {
   "name": "SDA, Schlüsseldepot-Adapter",
   "gruppe": "fire",
   "bereich": false
  },
  "fse": {
   "name": "FSE, Freischaltelement",
   "gruppe": "fire",
   "bereich": false
  },
  "fbl": {
   "name": "Feuerwehr-Blitzleuchte",
   "gruppe": "fire",
   "bereich": false
  },
  "plan_box": {
   "name": "Laufkartendepot",
   "gruppe": "fire",
   "bereich": false
  },
  "fire_ue": {
   "name": "Übertragungseinrichtung Brand",
   "gruppe": "fire",
   "bereich": false
  },
  "reader": {
   "name": "Kartenleser",
   "gruppe": "access",
   "bereich": false
  },
  "lock": {
   "name": "Türöffner / Motorschloss",
   "gruppe": "access",
   "bereich": false
  }
 },
 "hindernisse": {
  "wall": {
   "name": "Wand",
   "hoehe": 2.5,
   "fest": false
  },
  "glass": {
   "name": "Glas",
   "hoehe": 2.5,
   "fest": false
  },
  "hedge": {
   "name": "Hecke / Zaun",
   "hoehe": 1.8,
   "fest": false
  },
  "building": {
   "name": "Gebäude",
   "hoehe": 6.0,
   "fest": true
  },
  "area": {
   "name": "Freie Fläche",
   "hoehe": 0.0,
   "fest": false
  },
  "tree": {
   "name": "Baum",
   "hoehe": 8.0,
   "fest": true
  },
  "object": {
   "name": "Gegenstand",
   "hoehe": 2.0,
   "fest": true
  }
 },
 "leuchte": {
  "kuerzel": "L",
  "vorgabe": {
   "hfov": 360.0,
   "range_m": 8.0,
   "height": 3.5
  }
 },
 "krone": 5.0,
 "geschosse": [
  {
   "name": "Innenraum EG",
   "base": 0.0,
   "indoor": true
  },
  {
   "name": "Innenraum 1. Etage",
   "base": 3.0,
   "indoor": true
  },
  {
   "name": "Balkon 1. Etage",
   "base": 3.0,
   "indoor": false
  },
  {
   "name": "Dach",
   "base": 6.0,
   "indoor": false
  },
  {
   "name": "Keller",
   "base": -2.6,
   "indoor": true
  }
 ]
};
