const fs = require('fs');
const html = fs.readFileSync('/home/chatapp/public_html/web/chat.html', 'utf8');
const lines = html.split('\n');
let depth = 0;
lines.forEach((line, i) => {
    const opens = (line.match(/<div/g) || []).length;
    const closes = (line.match(/<\/div>/g) || []).length;
    depth += opens - closes;
});
console.log('Final depth:', depth);
