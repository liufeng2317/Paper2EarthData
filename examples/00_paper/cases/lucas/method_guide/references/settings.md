# Settings we used

Values of the original dataset. For a new dataset, keep them where the reasons still hold and change them where the new data call for it.

| Setting | Value | Step | Origin | Meaning |
| --- | --- | --- | --- | --- |
| input_archive | lucas_harmo_uf.zip | construct | human | Relative name of the compatible LUCAS ZIP archive in the input directory. |
| archive_member | lucas_harmo_uf.csv | construct | human | CSV member to read from the parameter-selected ZIP archive. |
| site_point_ids | [] | construct | human | Point IDs defining the site scope; an empty array selects every point in the archive. |
| survey_years | [2012, 2015, 2018] | construct | human | Exactly three distinct survey years in increasing order; these define the time window and year-stamped LC1 columns. |
| n_clusters | 8 | construct | human | One cluster for each requested semantic class. |
| random_seed | 20261030 | construct | agent | Fixed K-means seed. |
| kmeans_n_init | 50 | construct | agent | Number of seeded initializations; lowest-inertia result is retained. |
| map_dpi | 240 | construct | agent | Output map resolution. |
