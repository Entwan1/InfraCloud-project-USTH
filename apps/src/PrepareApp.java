import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaRDD;
import org.apache.spark.api.java.JavaSparkContext;

/**
 * Data preparation (run by get-data.sh): rewrites the raw lineitem file into <nbFiles> files
 * compressed with the given codec. A snappy or zstd text file cannot be split (one file = one task),
 * so every copy gets the same number of files and is read with the same number of tasks.
 *
 * Usage: PrepareApp <rawFile> <outputDir> <none|snappy|zstd> <nbFiles>
 */
public class PrepareApp {

    public static void main(String[] args) {
        String rawFile = args[0];
        String outputDir = args[1];
        String codec = args[2];
        int nbFiles = Integer.parseInt(args[3]);

        JavaSparkContext sc = new JavaSparkContext(new SparkConf().setAppName("PrepareApp"));

        // nbFiles partitions of the same size, written as one file each (no shuffle)
        JavaRDD<String> lines = sc.textFile(rawFile, nbFiles);

        if (codec.equals("none")) {
            lines.saveAsTextFile(outputDir);
        } else {
            Class<? extends CompressionCodec> codecClass = codec.equals("zstd") ? ZStandardCodec.class : SnappyCodec.class;
            lines.saveAsTextFile(outputDir, codecClass);
        }
        sc.close();
    }
}
