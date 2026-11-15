import org.apache.spark.api.java.JavaPairRDD;
import org.apache.spark.api.java.JavaSparkContext;
import org.apache.spark.sql.SparkSession;
import scala.Tuple2;

/**
 * Application mixte : jointure lineitem et orders sur le numéro de commande,
 * puis chiffre d'affaires et nombre de lignes par (priorité de commande, mode d'expédition).
 *
 * Usage : JoinAggApp <dossierDonnées>
 */
public class JoinAggApp {

    public static void main(String[] args) throws Exception {

        String inputDir = args[0];

        SparkSession spark = SparkSession.builder().appName("JoinAggApp").getOrCreate();
        JavaSparkContext sc = new JavaSparkContext(spark.sparkContext());
        long start = System.nanoTime();

        JavaPairRDD<Long, Tuple2<String, Double>> lines = spark.read().parquet(inputDir + "/lineitem")
            .select("l_orderkey", "l_shipmode", "l_extendedprice", "l_discount")
            .javaRDD()
            .mapToPair(row -> new Tuple2<Long, Tuple2<String, Double>>(
                row.getLong(0),
                new Tuple2<String, Double>(row.getString(1),
                    row.getDecimal(2).doubleValue() * (1 - row.getDecimal(3).doubleValue()))));

        JavaPairRDD<Long, String> orders = spark.read().parquet(inputDir + "/orders")
            .select("o_orderkey", "o_orderpriority")
            .javaRDD()
            .mapToPair(row -> new Tuple2<Long, String>(row.getLong(0), row.getString(1)));

        JavaPairRDD<Tuple2<String, String>, Tuple2<Double, Long>> stats = lines.join(orders)
            .mapToPair(t -> new Tuple2<Tuple2<String, String>, Tuple2<Double, Long>>(
                new Tuple2<String, String>(t._2._2, t._2._1._1),
                new Tuple2<Double, Long>(t._2._1._2, 1L)))
            .reduceByKey((a, b) -> new Tuple2<Double, Long>(a._1 + b._1, a._2 + b._2));

        for (Tuple2<Tuple2<String, String>, Tuple2<Double, Long>> t : stats.collect()) {
            System.out.println(t._1._1 + " " + t._1._2 + " CA=" + t._2._1 + " lignes=" + t._2._2);
        }

        long timeMs = (System.nanoTime() - start) / 1_000_000;
        System.out.println("RESULT app=joinagg input=" + inputDir + " time_ms=" + timeMs);
        sc.close();
    }
}