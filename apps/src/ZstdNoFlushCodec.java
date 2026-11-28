import java.io.FilterOutputStream;
import java.io.IOException;
import java.io.OutputStream;

import org.apache.spark.SparkConf;
import org.apache.spark.io.ZStdCompressionCodec;

/**
 * Spark's zstd codec for the shuffle, except that flush() is ignored (close() still writes everything).
 * Kryo flushes the stream every 4 KB, and after each element of a Tuple2: Spark's zstd stream then ends a
 * compressed block each time (more CPU, lower ratio). Spark's lz4 stream already ignores flush().
 *
 * Usage: --conf spark.io.compression.codec=ZstdNoFlushCodec
 */
public class ZstdNoFlushCodec extends ZStdCompressionCodec {

    public ZstdNoFlushCodec(SparkConf conf) {
        super(conf);
    }

    @Override
    public OutputStream compressedOutputStream(OutputStream s) {
        return new FilterOutputStream(super.compressedOutputStream(s)) {
            @Override
            public void write(byte[] b, int off, int len) throws IOException {
                out.write(b, off, len);
            }

            @Override
            public void flush() {
            }
        };
    }
}
