import sqlite3
import pandas as pd
import numpy as np
import re
import matplotlib.pyplot as plt
import seaborn as sns
import os

# --- INSTÄLLNINGAR ---
DATABAS_PATH = r"[SOKVAG]" 
OUTPUT_MAP = r"[SOKVAG]"

class QualCoderQAV4:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.load_data()
        
    def load_data(self):
        q_select = "SELECT ct.cid, ct.fid, ct.pos0, ct.pos1, ct.seltext, "
        q_names = "cn.name as code_name, cc.name as category_name, "
        q_source = "s.fulltext, s.name as filename "
        q_from = "FROM code_text ct "
        q_join1 = "JOIN code_name cn ON ct.cid = cn.cid "
        q_join2 = "LEFT JOIN code_cat cc ON cn.catid = cc.catid "
        q_join3 = "JOIN source s ON ct.fid = s.id"
        
        query = q_select + q_names + q_source + q_from + q_join1 + q_join2 + q_join3
        self.codings = pd.read_sql_query(query, self.conn)
        self.sources = pd.read_sql_query("SELECT id, name, fulltext FROM source", self.conn)

    def identify_excluded_ranges(self, text):
        excluded = list() 
        # Fångar ALLT inom hakparenteser, oavsett om det är bokstäver, ord eller tidsstämplar
        pattern = r'\[.*?\]'
        for match in re.finditer(pattern, text, flags=re.MULTILINE | re.DOTALL):
            excluded.append((int(match.start()), int(match.end())))
        return excluded

    def _find_contiguous_regions(self, mask):
        padded = np.insert(np.append(mask, False), 0, False)
        diff = np.diff(padded.astype(int))
        
        starts_tuple = np.where(diff == 1)
        ends_tuple = np.where(diff == -1)
        
        starts_array = next(iter(starts_tuple))
        ends_array = next(iter(ends_tuple))
        
        result_list = list()
        for s, e in zip(starts_array, ends_array):
            result_list.append((int(s), int(e)))
            
        return result_list

    def run_density_diagnostics(self, min_uncoded_length=100, overcode_threshold=4):
        diagnostics_report = list() 
        
        for _, source in self.sources.iterrows():
            fid = source.get('id')
            fname = source.get('name')
            text = source.get('fulltext')
            doc_len = len(text)
            
            if doc_len == 0: 
                continue 
            
            density = np.zeros(doc_len, dtype=int)
            
            # Applicera maskeringsregeln för hakparenteser på diagnostiken
            for start, end in self.identify_excluded_ranges(text):
                density[start:end] = -1
            
            doc_codings = self.codings[self.codings.fid == fid]
            for _, row in doc_codings.iterrows():
                start_idx = int(max(0, row.get('pos0')))
                end_idx = int(min(doc_len, row.get('pos1')))
                density[start_idx:end_idx] += 1
                
            uncoded_mask = (density == 0)
            for start, end in self._find_contiguous_regions(uncoded_mask):
                if (end - start) >= min_uncoded_length:
                    snippet = text[start:end].strip()
                    if len(snippet) > 0:
                        utdrag = snippet[:150] + " [...]"
                        diagnostics_report.append({
                            'Dokument': fname, 
                            'Klassifikation': 'UNDERKODAD', 
                            'Textutdrag': utdrag, 
                            'Längd': end - start, 
                            'Info': '0 koder'
                        })
                        
            overcoded_mask = (density >= overcode_threshold)
            for start, end in self._find_contiguous_regions(overcoded_mask):
                m1 = doc_codings.pos0 < end
                m2 = doc_codings.pos1 > start
                active_codes = doc_codings[m1 & m2]['code_name'].unique().tolist()
                
                snippet = text[start:end].strip()
                if len(snippet) > 0:
                    utdrag = snippet[:150] + " [...]"
                    koder_str = ", ".join(active_codes)
                    diagnostics_report.append({
                        'Dokument': fname, 
                        'Klassifikation': 'ÖVERKODAD', 
                        'Textutdrag': utdrag, 
                        'Längd': end - start, 
                        'Info': f"Koder: {koder_str}"
                    })
                
        out_file = os.path.join(OUTPUT_MAP, "[DATA_ELLER_RESULTATFIL].csv")
        if len(diagnostics_report) > 0:
            df = pd.DataFrame(diagnostics_report)
        else:
            df = pd.DataFrame()
        df.to_csv(out_file, index=False, encoding='utf-8-sig', sep=';', decimal=',')
        print("[DATA_ELLER_RESULTATFIL].csv")

    def run_analysis(self):
        codes = self.codings['code_name'].unique()
        if len(codes) == 0: 
            return 
        
        # 1. Förbered statistik
        stats_dict = dict()
        for c in codes:
            kategori_lista = self.codings[self.codings['code_name'] == c]['category_name'].dropna().unique()
            kat_namn = kategori_lista[0] if len(kategori_lista) > 0 else 'Ingen kategori'
            stats_dict[c] = {'Kategori': kat_namn, 'Frekvens': 0, 'Tecken': 0, 'Ord': 0}
            
        total_freq = len(self.codings)
        total_chars = 0
        total_words = 0
        
        # 2. Räkna ord och tecken (exklusive hakparenteser)
        for _, source in self.sources.iterrows():
            fid = source.get('id')
            text = source.get('fulltext')
            doc_len = len(text)
            if doc_len == 0: 
                continue
            
            valid_mask = np.ones(doc_len, dtype=int)
            text_list = list(text)
            
            # Maskera bort text i hakparenteser
            for start, end in self.identify_excluded_ranges(text):
                valid_mask[start:end] = 0
                for idx in range(start, end):
                    text_list[idx] = ' '
            clean_text = "".join(text_list)
            
            doc_codings = self.codings[self.codings.fid == fid]
            for _, row in doc_codings.iterrows():
                c_name = row.get('code_name')
                start_idx = int(max(0, row.get('pos0')))
                end_idx = int(min(doc_len, row.get('pos1')))
                
                v_chars = int(np.sum(valid_mask[start_idx:end_idx]))
                v_words = len(clean_text[start_idx:end_idx].split())
                
                stats_dict[c_name]['Frekvens'] += 1
                stats_dict[c_name]['Tecken'] += v_chars
                stats_dict[c_name]['Ord'] += v_words
                
                total_chars += v_chars
                total_words += v_words

        df_stats = pd.DataFrame.from_dict(stats_dict, orient='index')
        df_stats.index.name = 'Kodnamn'
        
        df_stats = df_stats.assign(
            Procent_Kodningar = lambda x: (x['Frekvens'] / total_freq * 100) if total_freq > 0 else 0.0,
            Procent_Tecken = lambda x: (x['Tecken'] / total_chars * 100) if total_chars > 0 else 0.0,
            Procent_Ord = lambda x: (x['Ord'] / total_words * 100) if total_words > 0 else 0.0
        )
        
        out_path1 = os.path.join(OUTPUT_MAP, "[DATA_ELLER_RESULTATFIL].csv")
        df_stats.sort_values(by='Frekvens', ascending=False).to_csv(out_path1, encoding='utf-8-sig', sep=';', decimal=',')
        print("[DATA_ELLER_RESULTATFIL].csv")

        # 3. Kalkylera Överlappning (Absolut och Jaccard)
        matrix_raw = pd.DataFrame(0, index=codes, columns=codes)
        for fid in self.sources['id'].unique():
            doc_codings = self.codings[self.codings.fid == fid]
            for i, r1 in doc_codings.iterrows():
                for j, r2 in doc_codings.iterrows():
                    if i >= j: 
                        continue 
                    if max(r1.get('pos0'), r2.get('pos0')) < min(r1.get('pos1'), r2.get('pos1')):
                        matrix_raw.at[r1.get('code_name'), r2.get('code_name')] += 1
                        matrix_raw.at[r2.get('code_name'), r1.get('code_name')] += 1

        matrix_jaccard = pd.DataFrame(0.0, index=codes, columns=codes)
        for c1 in codes:
            for c2 in codes:
                if c1 == c2:
                    matrix_jaccard.at[c1, c2] = 100.0 
                else:
                    overlap = float(matrix_raw.at[c1, c2])
                    f1 = stats_dict[c1]['Frekvens']
                    f2 = stats_dict[c2]['Frekvens']
                    union = float(f1 + f2) - overlap
                    if union > 0:
                        matrix_jaccard.at[c1, c2] = (overlap / union) * 100.0

        new_labels = [f"{c} (n={stats_dict[c]['Frekvens']}, {df_stats.at[c, 'Procent_Kodningar']:.1f}%)" for c in codes]
        matrix_raw.index = matrix_raw.columns = new_labels
        matrix_jaccard.index = matrix_jaccard.columns = new_labels
        
        # 4. Generera Heatmaps
        plt.figure(figsize=(14, 12))
        sns.heatmap(matrix_raw, cmap='YlGnBu', annot=True, fmt='d')
        plt.title('Kod-överlappning (Absoluta tal)')
        plt.tight_layout()
        plt.savefig(os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].png'), dpi=300)
        plt.close() 
        print("[DATA_ELLER_RESULTATFIL].png")

        plt.figure(figsize=(14, 12))
        sns.heatmap(matrix_jaccard, cmap='Reds', annot=True, fmt='.1f')
        plt.title('Kod-överlappning (Jaccard Index %)')
        plt.tight_layout()
        plt.savefig(os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].png'), dpi=300)
        plt.close() 
        print("[DATA_ELLER_RESULTATFIL].png")

    def run_saturation(self):
        obs = set()
        cum = list()
        fids = sorted(self.sources['id'].unique())
        if len(fids) == 0: 
            return
        
        for fid in fids:
            unika = self.codings[self.codings.fid == fid]['code_name'].unique()
            obs.update(unika)
            cum.append(len(obs))
            
        df_sat = pd.DataFrame({
            'Intervju_Nummer': range(1, len(fids) + 1),
            'Ackumulerade_Unika_Koder': cum
        })
        out_sat_csv = os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].csv')
        df_sat.to_csv(out_sat_csv, index=False, encoding='utf-8-sig', sep=';', decimal=',')
        print("[DATA_ELLER_RESULTATFIL].csv")
            
        plt.figure(figsize=(10, 6))
        plt.step(range(1, len(fids) + 1), cum, where='post', marker='o', linewidth=2, color='darkred')
        plt.title('Mättnadsanalys över tid')
        plt.xlabel('Antal analyserade intervjuer')
        plt.ylabel('Totalt antal unika koder funna')
        plt.grid(True, linestyle='--')
        plt.savefig(os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].png'), dpi=300)
        print("[DATA_ELLER_RESULTATFIL].png")
        plt.close()

    def run_category_distribution(self):
        counts = self.codings['category_name'].fillna('Ingen kategori').value_counts()
        if counts.empty: 
            return
        
        out_cat_csv = os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].csv')
        counts.to_frame(name='Antal_Kodningar').to_csv(out_cat_csv, index_label='Kategori', encoding='utf-8-sig', sep=';', decimal=',')
        print("[DATA_ELLER_RESULTATFIL].csv")
        
        plt.figure(figsize=(12, 6))
        ax = counts.plot(kind='bar', color='steelblue', edgecolor='black')
        plt.title('Fördelning av koder per Kategori')
        plt.xticks(rotation=45, ha='right')
        
        for p in ax.patches: 
            h = p.get_height()
            ax.annotate(str(int(h)), (p.get_x(), h * 1.02))
            
        plt.tight_layout()
        plt.savefig(os.path.join(OUTPUT_MAP, '[DATA_ELLER_RESULTATFIL].png'), dpi=300)
        print("[DATA_ELLER_RESULTATFIL].png")
        plt.close()

if __name__ == "__main__":
    if not os.path.exists(OUTPUT_MAP):
        os.makedirs(OUTPUT_MAP)
        
    print("Startar analys version 4...")
    qa = QualCoderQAV4(DATABAS_PATH)
    qa.run_density_diagnostics()
    qa.run_analysis()
    qa.run_saturation()
    qa.run_category_distribution()
    print(f"Alla exporter är färdiga! Titta i {OUTPUT_MAP}")