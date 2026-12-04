"""
Karınca Kolonisi Optimizasyonu (Ant Colony Optimization - ACO)
==============================================================

Problem: Gezgin Satıcı Problemi (TSP). Arıza ekibi DEPODAN (index 0) çıkar,
15 mahallenin her birine TAM BİR KEZ uğrar ve tekrar DEPOYA döner.
Amaç: toplam maliyeti (km ya da dakika) en aza indirmek.

Fikir (gerçek karıncalardan):
    Karıncalar yürüdükleri yola "feromon" bırakır. Kısa yoldan dönen karınca daha
    sık gidip gelir, o yolda daha çok feromon birikir; diğer karıncalar da
    feromonu yoğun yolları tercih eder. Zamanla feromon buharlaşır, böylece
    kötü yollar unutulur.

Bir karıncanın i noktasından j noktasına gitme olasılığı:

                    tau[i][j]^alpha * eta[i][j]^beta
    P(i -> j) = -----------------------------------------      (j henüz ziyaret edilmemişse)
                 Σ_k  tau[i][k]^alpha * eta[i][k]^beta

    tau  : feromon miktarı       (koloninin "hafızası")
    eta  : sezgisel bilgi = 1 / mesafe   (yakın olan daha çekici)
    alpha: feromonun önemi       (büyükse karıncalar sürüyü takip eder)
    beta : mesafenin önemi       (büyükse karıncalar açgözlü / en yakına gider)

Her iterasyonun sonunda feromon güncellemesi:

    tau[i][j] = (1 - rho) * tau[i][j]  +  Σ_karınca  Q / L_karınca   (karınca i->j kenarını kullandıysa)

    rho : buharlaşma oranı (0-1)
    Q   : feromon sabiti (bırakılan toplam feromon miktarı)
    L   : karıncanın tur uzunluğu -> kısa tur = daha çok feromon
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class ACOParams:
    """Algoritmanın tüm ayarlanabilir parametreleri (Streamlit kenar çubuğundan gelir)."""

    n_ants: int = 30  # karınca sayısı
    n_iterations: int = 200  # iterasyon sayısı
    alpha: float = 1.0  # feromon ağırlığı (α)
    beta: float = 3.0  # mesafe (sezgisel) ağırlığı (β)
    evaporation: float = 0.1  # buharlaşma oranı (ρ)
    Q: float = 100.0  # feromon sabiti
    seed: int | None = 42  # tekrarlanabilir sonuç için rastgelelik tohumu (None = her seferinde farklı)


@dataclass
class ACOResult:
    best_tour: list[int]  # ör. [0, 5, 3, ..., 0]  (depodan başlar, depoda biter)
    best_length: float  # en iyi turun toplam maliyeti
    best_per_iteration: list[float] = field(default_factory=list)  # o ana kadarki en iyi (grafik için)
    iteration_best: list[float] = field(default_factory=list)  # sadece o iterasyondaki en iyi
    iteration_mean: list[float] = field(default_factory=list)  # o iterasyondaki ortalama tur
    found_at_iteration: int = 0  # en iyi tur kaçıncı iterasyonda bulundu


class AntColony:
    def __init__(self, cost_matrix, params: ACOParams, start: int = 0):
        """
        cost_matrix : N x N matris (km veya dakika). cost[i][j] = i'den j'ye maliyet.
                      Google verisinde tek yönlü yollar yüzünden cost[i][j] != cost[j][i]
                      olabilir; algoritma bunu doğal olarak destekler.
        start       : başlangıç/bitiş noktası (depo) indeksi.
        """
        self.cost = np.asarray(cost_matrix, dtype=float)
        self.n = len(self.cost)
        self.p = params
        self.start = start
        self.rng = np.random.default_rng(params.seed)

        # Sezgisel bilgi eta = 1 / mesafe. Köşegen (i==i) 0 olduğu için sıfıra bölmeyi önlüyoruz.
        with np.errstate(divide="ignore"):
            self.eta = np.where(self.cost > 0, 1.0 / self.cost, 0.0)

        # Başlangıçta tüm yollarda eşit (küçük) feromon var: hiçbir yol "favori" değil.
        self.tau = np.ones((self.n, self.n))

    # ------------------------------------------------------------------
    def tour_length(self, tour: list[int]) -> float:
        """Turun toplam maliyeti: ardışık her (i, j) çiftinin maliyetlerinin toplamı."""
        return float(sum(self.cost[i][j] for i, j in zip(tour[:-1], tour[1:])))

    # ------------------------------------------------------------------
    def _build_tour(self) -> list[int]:
        """Tek bir karıncanın depodan başlayıp tüm noktaları gezip depoya dönmesi."""
        tour = [self.start]
        unvisited = set(range(self.n)) - {self.start}

        while unvisited:
            current = tour[-1]
            candidates = np.array(sorted(unvisited))

            # Olasılık formülünün payı: tau^alpha * eta^beta
            attractiveness = (self.tau[current, candidates] ** self.p.alpha) * (
                self.eta[current, candidates] ** self.p.beta
            )
            total = attractiveness.sum()
            if total == 0:  # sayısal olarak hepsi 0 olursa eşit olasılık ver
                probabilities = np.full(len(candidates), 1 / len(candidates))
            else:
                probabilities = attractiveness / total

            # Rulet tekerleği seçimi: olasılığı yüksek olan daha sık seçilir ama
            # düşük olanın da şansı vardır (keşif / exploration).
            next_node = int(self.rng.choice(candidates, p=probabilities))
            tour.append(next_node)
            unvisited.remove(next_node)

        tour.append(self.start)  # ekip depoya geri döner
        return tour

    # ------------------------------------------------------------------
    def _update_pheromones(self, tours: list[list[int]], lengths: list[float]) -> None:
        """1) Buharlaştır  2) Her karınca kendi turuna Q / L kadar feromon bıraksın."""
        self.tau *= 1.0 - self.p.evaporation  # buharlaşma

        for tour, length in zip(tours, lengths):
            deposit = self.p.Q / length  # kısa tur -> daha çok feromon
            for i, j in zip(tour[:-1], tour[1:]):
                self.tau[i, j] += deposit

        # Feromonun tamamen sıfırlanıp olasılıkları bozmasını önlemek için alt sınır
        np.maximum(self.tau, 1e-10, out=self.tau)

    # ------------------------------------------------------------------
    def run(self, progress_callback=None) -> ACOResult:
        """Ana döngü: her iterasyonda tüm karıncalar tur kurar, sonra feromon güncellenir."""
        best_tour, best_length, found_at = None, float("inf"), 0
        best_hist, iter_best_hist, iter_mean_hist = [], [], []

        for it in range(self.p.n_iterations):
            tours = [self._build_tour() for _ in range(self.p.n_ants)]
            lengths = [self.tour_length(t) for t in tours]

            # Bu iterasyonun en iyisi, genel en iyiden iyiyse kaydet
            k = int(np.argmin(lengths))
            if lengths[k] < best_length:
                best_tour, best_length, found_at = tours[k], lengths[k], it + 1

            self._update_pheromones(tours, lengths)

            best_hist.append(best_length)
            iter_best_hist.append(lengths[k])
            iter_mean_hist.append(float(np.mean(lengths)))
            if progress_callback:
                progress_callback(it + 1, self.p.n_iterations, best_length)

        return ACOResult(best_tour, best_length, best_hist, iter_best_hist, iter_mean_hist, found_at)


def nearest_neighbor_tour(cost_matrix, start: int = 0) -> tuple[list[int], float]:
    """Karşılaştırma için basit 'en yakın komşu' sezgiseli: her adımda en yakın noktaya git."""
    cost = np.asarray(cost_matrix, dtype=float)
    n = len(cost)
    tour, unvisited = [start], set(range(n)) - {start}
    while unvisited:
        nxt = min(unvisited, key=lambda j: cost[tour[-1], j])
        tour.append(nxt)
        unvisited.remove(nxt)
    tour.append(start)
    return tour, float(sum(cost[i, j] for i, j in zip(tour[:-1], tour[1:])))
