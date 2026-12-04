# Karınca Kolonisi Algoritması (ACO) ile TSP çözümü
#
# Ekip depodan (0. nokta) çıkıyor, her mahalleye bir kez uğruyor ve depoya dönüyor.
#
# Karınca i noktasındayken j'ye gitme olasılığı:
#   P(i,j) = tau[i,j]^alpha * eta[i,j]^beta / (tüm gidilmemiş k'lar için toplam)
#   tau = feromon, eta = 1 / mesafe
#
# Her iterasyon sonunda:
#   tau = (1 - rho) * tau          (buharlaşma)
#   tau[i,j] += Q / L              (her karınca kendi turundaki kenarlara, L = tur uzunluğu)

import numpy as np


def tur_uzunlugu(tur, mesafe):
    toplam = 0
    for k in range(len(tur) - 1):
        toplam += mesafe[tur[k]][tur[k + 1]]
    return toplam


def tur_olustur(mesafe, feromon, eta, alpha, beta, rng):
    n = len(mesafe)
    tur = [0]  # depodan başla
    gidilmedi = list(range(1, n))

    while gidilmedi:
        i = tur[-1]
        # her aday için çekicilik = feromon^alpha * (1/mesafe)^beta
        cekicilik = np.array([feromon[i][j] ** alpha * eta[i][j] ** beta for j in gidilmedi])
        olasilik = cekicilik / cekicilik.sum()
        # rulet tekerleği ile seçim
        secilen = rng.choice(len(gidilmedi), p=olasilik)
        tur.append(gidilmedi.pop(secilen))

    tur.append(0)  # depoya dön
    return tur


def aco(mesafe, karinca_sayisi=30, iterasyon=200, alpha=1.0, beta=3.0, rho=0.1, Q=100, seed=42):
    mesafe = np.array(mesafe, dtype=float)
    n = len(mesafe)
    rng = np.random.default_rng(seed)

    feromon = np.ones((n, n))  # başta her yolda eşit feromon
    eta = np.zeros((n, n))
    eta[mesafe > 0] = 1 / mesafe[mesafe > 0]

    en_iyi_tur = None
    en_iyi_uzunluk = float("inf")
    gecmis = []  # her iterasyondaki en iyi uzunluk (grafik için)

    for it in range(iterasyon):
        turlar = [tur_olustur(mesafe, feromon, eta, alpha, beta, rng) for _ in range(karinca_sayisi)]
        uzunluklar = [tur_uzunlugu(t, mesafe) for t in turlar]

        for t, L in zip(turlar, uzunluklar):
            if L < en_iyi_uzunluk:
                en_iyi_tur, en_iyi_uzunluk = t, L

        # feromon güncelleme
        feromon = feromon * (1 - rho)
        for t, L in zip(turlar, uzunluklar):
            for k in range(len(t) - 1):
                feromon[t[k]][t[k + 1]] += Q / L

        gecmis.append(en_iyi_uzunluk)

    return en_iyi_tur, en_iyi_uzunluk, gecmis


def en_yakin_komsu(mesafe):
    # karşılaştırma için: her adımda en yakın gidilmemiş noktaya git
    n = len(mesafe)
    tur = [0]
    gidilmedi = list(range(1, n))
    while gidilmedi:
        j = min(gidilmedi, key=lambda x: mesafe[tur[-1]][x])
        tur.append(j)
        gidilmedi.remove(j)
    tur.append(0)
    return tur, tur_uzunlugu(tur, mesafe)
