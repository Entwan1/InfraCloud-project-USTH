import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.CompressionCodecFactory;

/**
 * Codec micro-benchmark: compresses then decompresses one file in memory, in one thread
 * (no disk, no network: the measured time is CPU time). Prints one CSV line:
 * codec,input_bytes,compressed_bytes,compress_ms,decompress_ms
 *
 * Usage: spark-submit --class CodecBench compression-bench.jar <file> <snappy|lz4|gzip|zstandard>
 */
public class CodecBench {

    public static void main(String[] args) throws Exception {
        Configuration conf = new Configuration();
        Path file = new Path(args[0]);
        CompressionCodec codec = new CompressionCodecFactory(conf).getCodecByName(args[1]);

        byte[] data;
        try (InputStream in = file.getFileSystem(conf).open(file)) {
            data = in.readAllBytes();
        }

        long t0 = System.nanoTime();
        ByteArrayOutputStream compressed = new ByteArrayOutputStream();
        try (OutputStream out = codec.createOutputStream(compressed)) {
            out.write(data);
        }
        long t1 = System.nanoTime();
        try (InputStream in = codec.createInputStream(new ByteArrayInputStream(compressed.toByteArray()))) {
            in.transferTo(OutputStream.nullOutputStream());     // decompress everything, keep nothing
        }
        long t2 = System.nanoTime();

        System.out.println(args[1] + "," + data.length + "," + compressed.size() + ","
                + (t1 - t0) / 1_000_000 + "," + (t2 - t1) / 1_000_000);
    }
}
