import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaRDD;
import org.apache.spark.api.java.JavaSparkContext;

import scala.Tuple2;

/**
 * I/O-bound application: sorts every line of lineitem by l_partkey and writes them back.
 * The whole table goes through the shuffle and is written again.
 *
 * Usage: SortApp <inputDir> <outputDir> <none|snappy|zstd>
 * The last argument is the codec of the output files (storage compression).
 */
public class SortApp {

    public static void main(String[] args) {
        String inputDir = args[0];
        String outputDir = args[1];
        String codec = args[2];

        SparkConf conf = new SparkConf().setAppName("SortApp");
        JavaSparkContext sc = new JavaSparkContext(conf);

        long t1 = System.currentTimeMillis();

        // lineitem line: l_orderkey|l_partkey|... -> key = l_partkey (field 1), value = the whole line
        JavaRDD<String> sorted = sc.textFile(inputDir)
            .mapToPair(line -> new Tuple2<Long, String>(Long.parseLong(line.split("\\|")[1]), line))
            .sortByKey()
            .values();

        if (codec.equals("none")) {
            sorted.saveAsTextFile(outputDir);
        } else {
            Class<? extends CompressionCodec> codecClass = codec.equals("zstd") ? ZStandardCodec.class : SnappyCodec.class;
            sorted.saveAsTextFile(outputDir, codecClass);
        }

        long t2 = System.currentTimeMillis();
        System.out.println("RESULT app_id=" + sc.sc().applicationId() + " start_ms=" + t1 + " end_ms=" + t2);
        sc.close();
    }
}
