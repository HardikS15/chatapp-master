const fs = require('fs');
const html = fs.readFileSync('/home/chatapp/public_html/web/chat.html', 'utf8');
const lines = html.split('\n');
let stack = [];
lines.forEach((line, i) => {
    let re = /<(div|section|header|footer|aside|main|button|input|span|svg)|<\/div>|<\/section>|<\/header>|<\/footer>|<\/aside>|<\/main>|<\/button>|<\/input>|<\/span>|<\/svg>/g;
    let match;
    while ((match = re.exec(line)) !== null) {
        if (match[0].startsWith('<') && !match[0].startsWith('</')) {
            let tag = match[0].match(/[a-z]+/)[0];
            stack.push({ tag: tag, line: i + 1, content: line.trim().substring(0, 50) });
        } else if (match[0].startsWith('</')) {
            let tag = match[0].match(/[a-z]+/)[0];
            if (stack.length > 0) {
                let last = stack[stack.length - 1];
                if (last.tag === tag) {
                    stack.pop();
                } else {
                    // console.log(`Mismatched close tag </${tag}> at line ${i+1}, expected </${last.tag}> (from line ${last.line})`);
                    // Just pop for now to see others
                    stack.pop();
                }
            }
        }
    }
});
console.log('Unclosed tags:', stack);
