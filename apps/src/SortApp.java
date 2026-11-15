import org.apache.spark.sql.SparkSession;

/**
 * Application I/O bound : tri de la table lineitem par numéro de produit
 *
 * Utilisation : SortApp <dossierDonnées> <dossierSortie>
 */
public class SortApp {

    public static void main(String[] args) throws Exception {

        String inputDir = args[0];
        String outputDir = args[1];

        SparkSession spark = SparkSession.builder().appName("SortApp").getOrCreate();
        long start = System.nanoTime();

        spark.read().parquet(inputDir + "/lineitem")
            .orderBy("l_partkey")
            .write().mode("overwrite").parquet(outputDir);

        long timeMs = (System.nanoTime() - start) / 1_000_000;
        System.out.println("RESULT app=sort input=" + inputDir + " time_ms=" + timeMs);
        spark.stop();
    }
}
