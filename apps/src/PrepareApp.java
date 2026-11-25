import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.spark.SparkConf;
import org.apache.spark.api.java.JavaRDD;
import org.apache.spark.api.java.JavaSparkContext;

/**
 * Data preparation (run by get-data.sh, not measured by run.py): rewrites the raw lineitem
 * text file into <nbFiles> files, compressed with the given codec.
 *
 * A text file compressed with snappy or zstd cannot be split: one file = one task.
 * Every copy (none, snappy, zstd) is cut into the same number of files, so every copy is
 * read with the same number of tasks and only the codec changes between them.
 *
 * Usage: PrepareApp <rawFile> <outputDir> <none|snappy|zstd> <nbFiles>
 */
public class PrepareApp {

    public static void main(String[] args) {
        String rawFile = args[0];
        String outputDir = args[1];
        String codec = args[2];
        int nbFiles = Integer.parseInt(args[3]);

        SparkConf conf = new SparkConf().setAppName("PrepareApp");
        JavaSparkContext sc = new JavaSparkContext(conf);

        long t1 = System.currentTimeMillis();

        // nbFiles partitions of the same size, written as one file each (no shuffle)
        JavaRDD<String> lines = sc.textFile(rawFile, nbFiles);

        if (codec.equals("none")) {
            lines.saveAsTextFile(outputDir);
        } else {
            Class<? extends CompressionCodec> codecClass = codec.equals("zstd") ? ZStandardCodec.class : SnappyCodec.class;
            lines.saveAsTextFile(outputDir, codecClass);
        }

        long t2 = System.currentTimeMillis();
        System.out.println("RESULT app=prepare codec=" + codec + " time_ms=" + (t2 - t1));
        sc.close();
    }
}
