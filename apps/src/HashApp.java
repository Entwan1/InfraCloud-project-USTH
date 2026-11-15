import org.apache.spark.api.java.JavaPairRDD;
import org.apache.spark.api.java.JavaSparkContext;
import org.apache.spark.sql.SparkSession;
import scala.Tuple2;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/**
 * Application CPU bound : hache chaque commentaire de lineitem N fois,
 * puis ajoute le premier octet du résultat par mode d'expédition.
 *
 * HashApp <dossierDonnées> <nbTours>
 *
 * plus nbTours est grand plus l'utilisation du CPU est importante.
 */
public class HashApp {

    public static void main(String[] args) throws Exception {

        String inputDir = args[0];
        int rounds = Integer.parseInt(args[1]);

        SparkSession spark = SparkSession.builder().appName("HashApp").getOrCreate();
        JavaSparkContext sc = new JavaSparkContext(spark.sparkContext());
        long start = System.nanoTime();

        JavaPairRDD<String, Long> result = spark.read().parquet(inputDir + "/lineitem")
            .select("l_shipmode", "l_comment")
            .javaRDD()
            .mapToPair(row -> new Tuple2<String, Long>(row.getString(0), hash(row.getString(1), rounds)))
            .reduceByKey((a, b) -> a + b);

        // 7 modes d'expédition
        for (Tuple2<String, Long> t : result.collect()) {
            System.out.println(t._1 + " " + t._2);
        }

        long timeMs = (System.nanoTime() - start) / 1_000_000;
        System.out.println("RESULT app=hash input=" + inputDir + " time_ms=" + timeMs);
        sc.close();
    }

    /** Applique SHA-256 un nombre de fois defini et renvoie le premier octet */
    static long hash(String text, int rounds) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        byte[] h = text.getBytes(StandardCharsets.UTF_8);
        for (int i = 0; i < rounds; i++) {
            h = sha.digest(h);
        }
        return Byte.toUnsignedLong(h[0]);
    }
}