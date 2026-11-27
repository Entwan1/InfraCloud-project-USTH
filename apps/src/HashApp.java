import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaPairRDD;
import org.apache.spark.api.java.JavaSparkContext;

import scala.Tuple2;

/**
 * CPU-bound application: hashes the comment of every lineitem line N times with SHA-256,
 * then sums the first byte of the result per ship mode (7 modes).
 * Same structure as the WordCount of the labs, with a heavy computation instead of the "1".
 *
 * Usage: HashApp <inputDir> <outputDir> <none|snappy|zstd> <rounds>
 * The more rounds, the more CPU per line.
 */
public class HashApp {

    public static void main(String[] args) {
        String inputDir = args[0];
        String outputDir = args[1];
        String codec = args[2];
        int rounds = Integer.parseInt(args[3]);

        SparkConf conf = new SparkConf().setAppName("HashApp");
        JavaSparkContext sc = new JavaSparkContext(conf);

        long t1 = System.currentTimeMillis();

        // field 14 = l_shipmode, field 15 = l_comment
        JavaPairRDD<String, Long> sums = sc.textFile(inputDir)
            .mapToPair(line -> {
                String[] fields = line.split("\\|");
                return new Tuple2<String, Long>(fields[14], hash(fields[15], rounds));
            })
            .reduceByKey((a, b) -> a + b);

        if (codec.equals("none")) {
            sums.saveAsTextFile(outputDir);
        } else {
            Class<? extends CompressionCodec> codecClass = codec.equals("zstd") ? ZStandardCodec.class : SnappyCodec.class;
            sums.saveAsTextFile(outputDir, codecClass);
        }

        long t2 = System.currentTimeMillis();
        System.out.println("RESULT app_id=" + sc.sc().applicationId() + " start_ms=" + t1 + " end_ms=" + t2);
        sc.close();
    }

    /** Applies SHA-256 'rounds' times and returns the first byte of the result. */
    static long hash(String text, int rounds) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        byte[] h = text.getBytes(StandardCharsets.UTF_8);
        for (int i = 0; i < rounds; i++) {
            h = sha.digest(h);
        }
        return Byte.toUnsignedLong(h[0]);
    }
}
