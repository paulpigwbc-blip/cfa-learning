const fs = require('fs');
const path = require('path');
const pdf = require('pdf-parse');

const pdfPath = path.join(__dirname, 'resources', 'CFA2026一级原版书+课后题', '课后题26', 'Volume 1 - Quantitive Methods 课后题.pdf');

const dataBuffer = fs.readFileSync(pdfPath);

pdf(dataBuffer).then(function(data) {
    console.log('Total pages:', data.numpages);
    console.log('=== FULL TEXT (first 5000 chars) ===');
    console.log(data.text.substring(0, 5000));
    
    // Save full text to file
    fs.writeFileSync(path.join(__dirname, 'pdf_full_text.txt'), data.text, 'utf-8');
    console.log('\n=== Full text saved to pdf_full_text.txt ===');
    console.log('Total text length:', data.text.length);
});
