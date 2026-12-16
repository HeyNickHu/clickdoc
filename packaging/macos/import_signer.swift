// Import a single RSA key from a pipe. Never cache the private key on disk.
// Use the file-based login keychain because /usr/bin/codesign resolves identities there.
import Foundation
import Security

func check(_ status: OSStatus) {
    if status != errSecSuccess {
        let reason = SecCopyErrorMessageString(status, nil) as String? ?? String(status)
        FileHandle.standardError.write(Data("钥匙串错误：\(reason)\n".utf8))
        exit(1)
    }
}

let args = CommandLine.arguments
guard args.count == 4 else { exit(2) }
var store: SecKeychain?
check(SecKeychainOpen(args[1], &store))
let certificateData = try Data(contentsOf: URL(fileURLWithPath: args[2]))
guard let cert = SecCertificateCreateWithData(nil, certificateData as CFData) else { exit(3) }
var signer: SecTrustedApplication?
check(SecTrustedApplicationCreateFromPath("/usr/bin/codesign", &signer))
var access: SecAccess?
check(SecAccessCreate(args[3] as CFString, [signer!] as CFArray, &access))
var params = SecItemImportExportKeyParameters()
params.version = UInt32(SEC_KEY_IMPORT_EXPORT_PARAMS_VERSION)
let usage = [kSecAttrCanSign] as CFArray
let attributes = [kSecAttrIsPermanent, kSecAttrIsSensitive] as CFArray
params.accessRef = .passUnretained(access!)
params.keyUsage = .passUnretained(usage)
params.keyAttributes = .passUnretained(attributes)
var format = SecExternalFormat.formatOpenSSL
var type = SecExternalItemType.itemTypePrivateKey
var items: CFArray?
let data = FileHandle.standardInput.readDataToEndOfFile()
withExtendedLifetime((access, usage, attributes)) {
    check(SecItemImport(data as CFData, nil, &format, &type, [], &params, store, &items))
}
let key = (items as! [SecKey])[0]
let flags = SecKeyCopyAttributes(key)! as NSDictionary
guard flags[kSecAttrIsExtractable] as? Bool == false else {
    check(SecItemDelete([kSecValueRef: key] as CFDictionary))
    exit(4)
}
let status = SecCertificateAddToKeychain(cert, store)
if status != errSecSuccess {
    check(SecItemDelete([kSecValueRef: key] as CFDictionary))
    check(status)
}
