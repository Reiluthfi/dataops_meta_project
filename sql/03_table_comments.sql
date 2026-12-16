-- Deskripsi tabel & kolom pada database tujuan untuk memperkaya representasi semantik
COMMENT ON TABLE public.customers   IS 'Pelanggan toko (customer): identitas dan kontak pembeli';
COMMENT ON TABLE public.suppliers   IS 'Pemasok / supplier barang';
COMMENT ON TABLE public.products    IS 'Produk / barang yang dijual: harga, stok, dan pemasok';
COMMENT ON TABLE public.orders      IS 'Pesanan / transaksi pembelian pelanggan; total_amount = total belanja per pesanan';
COMMENT ON TABLE public.order_items IS 'Rincian item per pesanan: produk, jumlah (qty), harga satuan';
COMMENT ON TABLE public.reviews     IS 'Ulasan dan rating (1-5) pelanggan terhadap produk';
COMMENT ON COLUMN public.reviews.rating      IS 'Rating produk 1-5; rata-rata pakai AVG(rating)';
COMMENT ON COLUMN public.orders.total_amount IS 'Total nilai pesanan (belanja) dalam mata uang currency';
COMMENT ON COLUMN public.orders.status       IS 'Status pesanan: pending, paid, shipped, completed, cancelled';
