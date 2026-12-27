package com.luch.mobile

import android.content.ContentResolver
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.io.SequenceInputStream
import java.util.Collections

// Keep bytes in this process only. Neither a URI nor a permission is retained.
// Every full chunk ends on a base64 boundary and fits in a short WebView call.
internal const val MAX_QUESTION_FILE = 20 * 1024 * 1024
internal const val FILE_BLOCK = 48 * 1024
private val supported = setOf("jpg","jpeg","png","webp","gif","pdf","doc","docx","xls","xlsx",
    "ppt","pptx","txt","md","csv","tsv","rtf","odt")
internal fun allowedFilename(name:String):Boolean =
    name.length<=320 && name.codePointCount(0,name.length)<=160 && name==name.trim() &&
    name.none { it=='/' || it=='\\' || it.isISOControl() || it=='\u2028' || it=='\u2029' ||
        Character.getType(it)==Character.FORMAT.toInt() } &&
    name.lastIndexOf('.')>0 && name.substringAfterLast('.').lowercase() in supported

internal class AttachmentLimit:IOException()
internal class MemoryFile:OutputStream() {
    private val buffers=mutableListOf<ByteArray>()
    var size=0
        private set
    val blocks get()=buffers.size
    private fun next():ByteArray {
        if(size>=MAX_QUESTION_FILE)throw AttachmentLimit()
        if(size%FILE_BLOCK==0)buffers.add(ByteArray(FILE_BLOCK))
        return buffers.last()
    }
    override fun write(b:Int) {
        next()[size%FILE_BLOCK]=b.toByte()
        size++
    }
    override fun write(b:ByteArray,off:Int,len:Int) {
        if(len>MAX_QUESTION_FILE-size)throw AttachmentLimit()
        var at=0
        while(at<len) {
            val n=minOf(FILE_BLOCK-size%FILE_BLOCK,len-at)
            b.copyInto(next(),size%FILE_BLOCK,off+at,off+at+n)
            at+=n
            size+=n
        }
    }
    private fun used(i:Int)=minOf(FILE_BLOCK,size-i*FILE_BLOCK)
    fun encoded(i:Int):String=Base64.encodeToString(buffers[i],0,used(i),Base64.NO_WRAP)
    fun stream():InputStream=SequenceInputStream(Collections.enumeration(
        buffers.mapIndexed { i,b -> ByteArrayInputStream(b,0,used(i)) }))
    fun clear() {
        buffers.forEach { it.fill(0) }
        buffers.clear()
        size=0
    }
    companion object {
        fun read(input:InputStream,claimed:Long?=null):MemoryFile {
            if(claimed!=null && claimed>MAX_QUESTION_FILE)throw AttachmentLimit()
            val out=MemoryFile()
            input.copyTo(out,FILE_BLOCK)
            require(out.size>0 && (claimed==null || claimed<0 || claimed==out.size.toLong()))
            return out
        }
    }
}

internal data class FileOwner(val scope:String,val user:String) {
    fun matches(feed:HomeFeed)=feed.status=="ready" && user.isNotBlank() && scope.isNotBlank() &&
        scope==feed.scope && user==feed.user
}
internal class FileAttempt(val owner:FileOwner,val photo:Boolean)
internal class QuestionAttachment(val owner:FileOwner,val name:String,val bytes:MemoryFile) {
    init {require(allowedFilename(name) && bytes.size in 1..MAX_QUESTION_FILE)}
    val preview=AttachmentPreview(name,bytes.size)
}
internal class AttachmentPreview(val name:String,val size:Int)
internal class FileControls(val selected:AttachmentPreview?=null,val loading:Boolean=false,
    val choose:(Boolean)->Unit={},val remove:()->Unit={})

// Android 8+ supports the platform ExifInterface. Decode a sampled bitmap and
// apply orientation before re-encoding. EXIF and location tags are not copied.
private fun asPhoto(source:MemoryFile):MemoryFile {
    val dims=BitmapFactory.Options().apply {inJustDecodeBounds=true}
    source.stream().use { BitmapFactory.decodeStream(it,null,dims) }
    require(dims.outWidth>0 && dims.outHeight>0)
    val orientation=source.stream().use { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION,1) }
    val opts=BitmapFactory.Options().apply { inSampleSize=1 }
    val maxEdge=if(Runtime.getRuntime().maxMemory()>=256L*1024*1024)4096 else 2048
    while(maxOf(dims.outWidth,dims.outHeight)/opts.inSampleSize>maxEdge)opts.inSampleSize*=2
    val raw=source.stream().use { requireNotNull(BitmapFactory.decodeStream(it,null,opts)) }
    source.clear()
    try {
        val matrix=Matrix().apply {
            when(orientation) {
                2->setScale(-1f,1f)
                3->setRotate(180f)
                4->setScale(1f,-1f)
                5->{setRotate(90f);postScale(-1f,1f)}
                6->setRotate(90f)
                7->{setRotate(-90f);postScale(-1f,1f)}
                8->setRotate(-90f)
            }
        }
        val bitmap=if(matrix.isIdentity)raw else Bitmap.createBitmap(raw,0,0,raw.width,raw.height,matrix,true)
        try {
            val result=MemoryFile()
            require(bitmap.compress(Bitmap.CompressFormat.JPEG,91,result))
            return result
        } finally { if(bitmap!==raw)bitmap.recycle() }
    } finally { raw.recycle() }
}

internal fun readQuestionFile(resolver:ContentResolver,uri:Uri,selection:FileAttempt):QuestionAttachment {
    require(uri.scheme=="content" && !uri.authority.isNullOrBlank())
    var name=if(selection.photo)"Photo.jpg" else ""
    var claimed:Long?=null
    resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE),null,null,null)?.use { cursor ->
        if(cursor.moveToFirst()) {
            val label=cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if(!selection.photo && label>=0)name=cursor.getString(label).orEmpty()
            val size=cursor.getColumnIndex(OpenableColumns.SIZE)
            if(size>=0 && !cursor.isNull(size))claimed=cursor.getLong(size)
        }
    }
    require(allowedFilename(name))
    val raw=requireNotNull(resolver.openInputStream(uri)).use { MemoryFile.read(it,claimed) }
    return QuestionAttachment(selection.owner,name,if(selection.photo)asPhoto(raw) else raw)
}
