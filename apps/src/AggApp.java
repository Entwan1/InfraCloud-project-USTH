import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaPairRDD;
import org.apache.spark.api.java.JavaSparkContext;

import scala.Tuple2;

/**
 * Balanced application: total price and checksum of the comments, per order.
 * The WordCount of the labs where the "word" is the order number and the "1" is
 * (price, checksum of the comment). The checksum is a few SHA-256 rounds (HashApp.hash):
 * a moderate computation per line, between SortApp (none) and HashApp (100 rounds).
 *
 * Usage: AggApp <inputDir> <outputDir> <none|snappy|zstd> <rounds>
 */
public class AggApp {

    public static void main(String[] args) {
        String inputDir = args[0];
        String outputDir = args[1];
        String codec = args[2];
        int rounds = Integer.parseInt(args[3]);

        SparkConf conf = new SparkConf().setAppName("AggApp");
        JavaSparkContext sc = new JavaSparkContext(conf);

        long t1 = System.currentTimeMillis();

        // field 0 = l_orderkey, field 5 = l_extendedprice, field 15 = l_comment
        JavaPairRDD<String, Tuple2<Double, Long>> totals = sc.textFile(inputDir)
            .mapToPair(line -> {
                String[] fields = line.split("\\|");
                Tuple2<Double, Long> value = new Tuple2<>(Double.parseDouble(fields[5]), HashApp.hash(fields[15], rounds));
                return new Tuple2<String, Tuple2<Double, Long>>(fields[0], value);
            })
            .reduceByKey((a, b) -> new Tuple2<>(a._1 + b._1, a._2 + b._2));

        if (codec.equals("none")) {
            totals.saveAsTextFile(outputDir);
        } else {
            Class<? extends CompressionCodec> codecClass = codec.equals("zstd") ? ZStandardCodec.class : SnappyCodec.class;
            totals.saveAsTextFile(outputDir, codecClass);
        }

        long t2 = System.currentTimeMillis();
        System.out.println("RESULT app_id=" + sc.sc().applicationId() + " start_ms=" + t1 + " end_ms=" + t2);
        sc.close();
    }
}
