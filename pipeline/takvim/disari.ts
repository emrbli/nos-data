// nosakademi-web `lib/sinav-takvimi.ts` olaylarını JSON olarak stdout'a yazar (salt okuma).
// Çalıştırma: nosakademi-web kökünde `npx tsx <bu dosya>` (tsconfig `@/` yolları için).
import { tumOlaylar } from '@/lib/sinav-takvimi';
process.stdout.write(JSON.stringify(tumOlaylar()));
